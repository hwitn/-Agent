"""TicketService 单测：状态机 / SLA / 合同外服务拦截 / 写操作四件套。"""

from __future__ import annotations

from datetime import date

import pytest
from app.core.exceptions import AppError, ConcurrencyConflictError
from app.repositories.assignments import AssignmentRepository
from app.repositories.audit import AuditLogRepository
from app.repositories.status_history import TicketStatusHistoryRepository
from app.schemas.customers import ServiceContractCreate
from app.schemas.tickets import (
    EscalationCreate,
    TicketAssign,
    TicketClose,
    TicketReopen,
    TicketStateChange,
    TicketTriage,
    TicketUpdate,
)
from app.services.customers import ServiceContractService
from app.services.escalations import EscalationService
from app.services.tickets import TicketService

from tests.unit.services._ticket_seed import (
    ADMIN,
    make_active_contract,
    make_customer,
    make_sla,
    make_staff,
    make_ticket,
)


def _svc(db) -> TicketService:
    return TicketService(db, ADMIN)


async def _to_pending_confirmation(db, ticket, staff_id: int):
    svc = _svc(db)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    t = await svc.assign(
        ticket.id, TicketAssign(to_staff_id=staff_id, lock_version=int(t.lock_version))
    )
    t = await svc.start_progress(ticket.id, TicketStateChange(lock_version=int(t.lock_version)))
    t = await svc.request_confirmation(
        ticket.id, TicketStateChange(lock_version=int(t.lock_version))
    )
    return t


@pytest.mark.anyio
async def test_create_generates_no_and_records_history(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    assert ticket.ticket_no.startswith("T") and ticket.ticket_status == "OPEN"
    hist = await TicketStatusHistoryRepository(db_session).list_by_ticket_id(ticket.id)
    assert hist[-1].to_status == "OPEN"
    logs = await AuditLogRepository(db_session).list_by_entity("ticket", ticket.id)
    assert logs[0].action == "create" and logs[0].operator == "admin"


@pytest.mark.anyio
async def test_create_idempotent_by_key(db_session) -> None:
    cid = await make_customer(db_session)
    svc = _svc(db_session)
    from app.schemas.tickets import TicketCreate

    a = await svc.create(
        TicketCreate(
            title="x",
            customer_id=cid,
            category="FAULT",
            ticket_priority="HIGH",
            idempotency_key="k1",
        )
    )
    b = await svc.create(
        TicketCreate(
            title="y",
            customer_id=cid,
            category="FAULT",
            ticket_priority="HIGH",
            idempotency_key="k1",
        )
    )
    assert a.id == b.id and b.title == "x"


@pytest.mark.anyio
async def test_create_rejects_inactive_contract(db_session) -> None:
    cid = await make_customer(db_session)
    contract = await ServiceContractService(db_session, ADMIN).create(
        ServiceContractCreate(
            contract_no="CT01",
            customer_id=cid,
            contract_level="STANDARD",
            contract_status="DRAFT",
            start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31),
        )
    )
    with pytest.raises(AppError, match="合同非生效状态"):
        await make_ticket(db_session, customer_id=cid, contract_id=contract.id)


@pytest.mark.anyio
async def test_create_rejects_out_of_coverage_category(db_session) -> None:
    cid = await make_customer(db_session)
    contract_id = await make_active_contract(db_session, cid, categories=("INSTALL",))
    with pytest.raises(AppError, match="合同服务范围不覆盖"):
        await make_ticket(db_session, customer_id=cid, contract_id=contract_id, category="FAULT")


@pytest.mark.anyio
async def test_create_computes_sla_deadline(db_session) -> None:
    cid = await make_customer(db_session)
    sla_id = await make_sla(db_session, "STANDARD", "HIGH", minutes=120)
    contract_id = await make_active_contract(db_session, cid, sla_policy_id=sla_id)
    ticket = await make_ticket(
        db_session, customer_id=cid, contract_id=contract_id, priority="HIGH"
    )
    assert ticket.sla_policy_id == sla_id and ticket.sla_due_at is not None


@pytest.mark.anyio
async def test_update_validates_category_and_bumps_version(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    svc = _svc(db_session)
    old = int(ticket.lock_version)
    upd = await svc.update(ticket.id, TicketUpdate(lock_version=old, title="新标题"))
    assert upd.title == "新标题" and upd.lock_version == old + 1
    with pytest.raises(AppError, match="非法工单类别"):
        await svc.update(
            ticket.id, TicketUpdate(lock_version=int(upd.lock_version), category="NOPE")
        )


@pytest.mark.anyio
async def test_triage_is_idempotent(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    svc = _svc(db_session)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    assert t.ticket_status == "TRIAGED"
    again = await svc.triage(
        ticket.id,
        TicketTriage(lock_version=int(t.lock_version), category="FAULT", ticket_priority="HIGH"),
    )
    assert again.lock_version == t.lock_version


@pytest.mark.anyio
async def test_update_stale_version_conflicts(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    svc = _svc(db_session)
    stale = int(ticket.lock_version)
    await svc.update(ticket.id, TicketUpdate(lock_version=stale, title="A"))
    with pytest.raises(ConcurrencyConflictError):
        await svc.update(ticket.id, TicketUpdate(lock_version=stale, title="B"))


@pytest.mark.anyio
async def test_assign_creates_assignment_and_sets_staff(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    svc = _svc(db_session)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    assigned = await svc.assign(
        ticket.id, TicketAssign(to_staff_id=staff_id, lock_version=int(t.lock_version))
    )
    assert assigned.ticket_status == "ASSIGNED" and assigned.assigned_staff_id == staff_id
    current = await AssignmentRepository(db_session).get_current(ticket.id)
    assert current is not None and current.to_staff_id == staff_id


@pytest.mark.anyio
async def test_assign_idempotent_same_staff(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    svc = _svc(db_session)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    first = await svc.assign(
        ticket.id, TicketAssign(to_staff_id=staff_id, lock_version=int(t.lock_version))
    )
    second = await svc.assign(
        ticket.id, TicketAssign(to_staff_id=staff_id, lock_version=int(first.lock_version))
    )
    assert second.lock_version == first.lock_version
    rows = await AssignmentRepository(db_session).list_by_ticket_id(ticket.id)
    assert len(rows) == 1


@pytest.mark.anyio
async def test_assign_from_open_fails(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="不可派单"):
        await _svc(db_session).assign(
            ticket.id,
            TicketAssign(to_staff_id=staff_id, lock_version=int(ticket.lock_version)),
        )


@pytest.mark.anyio
async def test_start_progress_sets_first_response(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    svc = _svc(db_session)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    t = await svc.assign(
        ticket.id, TicketAssign(to_staff_id=staff_id, lock_version=int(t.lock_version))
    )
    started = await svc.start_progress(
        ticket.id, TicketStateChange(lock_version=int(t.lock_version))
    )
    assert started.ticket_status == "IN_PROGRESS" and started.first_response_at is not None


@pytest.mark.anyio
async def test_close_blocked_without_confirmation(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    t = await _to_pending_confirmation(db_session, ticket, staff_id)
    with pytest.raises(AppError, match="客户尚未确认"):
        await _svc(db_session).close(ticket.id, TicketClose(lock_version=int(t.lock_version)))


@pytest.mark.anyio
async def test_close_succeeds_without_confirmation_requirement(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    t = await _to_pending_confirmation(db_session, ticket, staff_id)
    closed = await _svc(db_session).close(ticket.id, TicketClose(lock_version=int(t.lock_version)))
    assert closed.ticket_status == "CLOSED" and closed.closed_at is not None


@pytest.mark.anyio
async def test_reopen_increments_count(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    t = await _to_pending_confirmation(db_session, ticket, staff_id)
    closed = await _svc(db_session).close(ticket.id, TicketClose(lock_version=int(t.lock_version)))
    reopened = await _svc(db_session).reopen(
        ticket.id,
        TicketReopen(lock_version=int(closed.lock_version), reopen_reason="问题复现"),
    )
    assert reopened.ticket_status == "IN_PROGRESS" and reopened.reopen_count == 1
    hist = await TicketStatusHistoryRepository(db_session).list_by_ticket_id(ticket.id)
    statuses = [h.to_status for h in hist]
    assert "REOPENED" in statuses


@pytest.mark.anyio
async def test_reopen_non_closed_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="仅已关闭工单可重开"):
        await _svc(db_session).reopen(
            ticket.id,
            TicketReopen(lock_version=int(ticket.lock_version), reopen_reason="x"),
        )


@pytest.mark.anyio
async def test_cancel_from_open(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    cancelled = await _svc(db_session).cancel(
        ticket.id, TicketStateChange(lock_version=int(ticket.lock_version))
    )
    assert cancelled.ticket_status == "CANCELLED"


@pytest.mark.anyio
async def test_close_blocked_by_unresolved_escalation(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    t = await _to_pending_confirmation(db_session, ticket, staff_id)
    await EscalationService(db_session, ADMIN).create(
        EscalationCreate(
            ticket_id=ticket.id,
            escalation_reason="需要二线支持",
            escalation_type="MANUAL",
            to_level="L2",
        )
    )
    with pytest.raises(AppError, match="存在未处理的升级申请"):
        await _svc(db_session).close(ticket.id, TicketClose(lock_version=int(t.lock_version)))
