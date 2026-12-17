"""EscalationService 单测：升级状态机 + 工单联动。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError
from app.repositories.audit import AuditLogRepository
from app.repositories.status_history import TicketStatusHistoryRepository
from app.schemas.tickets import EscalationCreate, EscalationDecision
from app.services.escalations import EscalationService
from app.services.tickets import TicketService

from tests.unit.services._ticket_seed import ADMIN, make_customer, make_ticket


def _svc(db) -> EscalationService:
    return EscalationService(db, ADMIN)


@pytest.mark.anyio
async def test_create_marks_ticket_escalated_and_audits(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    esc = await _svc(db_session).create(
        EscalationCreate(
            ticket_id=ticket.id,
            escalation_reason="重大故障",
            escalation_type="MANUAL",
            to_level="L2",
        )
    )
    assert esc.escalation_status == "REQUESTED" and esc.requested_by == "admin"
    refreshed = await TicketService(db_session, ADMIN).get(ticket.id)
    assert refreshed.ticket_status == "ESCALATED"
    hist = await TicketStatusHistoryRepository(db_session).list_by_ticket_id(ticket.id)
    assert any(h.to_status == "ESCALATED" for h in hist)
    logs = await AuditLogRepository(db_session).list_by_entity("escalation", esc.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_create_with_unresolved_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    await _svc(db_session).create(
        EscalationCreate(
            ticket_id=ticket.id, escalation_reason="r1", escalation_type="MANUAL", to_level="L2"
        )
    )
    with pytest.raises(AppError, match="存在未处理的升级申请"):
        await _svc(db_session).create(
            EscalationCreate(
                ticket_id=ticket.id,
                escalation_reason="r2",
                escalation_type="MANUAL",
                to_level="L3",
            )
        )


@pytest.mark.anyio
async def test_approve_then_execute(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    esc = await _svc(db_session).create(
        EscalationCreate(
            ticket_id=ticket.id, escalation_reason="r", escalation_type="MANUAL", to_level="L2"
        )
    )
    approved = await _svc(db_session).approve(
        esc.id, EscalationDecision(lock_version=int(esc.lock_version), approval_comment="同意")
    )
    assert approved.escalation_status == "APPROVED" and approved.approved_by == ADMIN.id
    again = await _svc(db_session).approve(
        esc.id,
        EscalationDecision(lock_version=int(approved.lock_version), approval_comment="同意"),
    )
    assert again.lock_version == approved.lock_version
    executed = await _svc(db_session).execute(esc.id, int(approved.lock_version))
    assert executed.escalation_status == "EXECUTED" and executed.executed_at is not None


@pytest.mark.anyio
async def test_reject_then_approve_invalid(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    esc = await _svc(db_session).create(
        EscalationCreate(
            ticket_id=ticket.id, escalation_reason="r", escalation_type="MANUAL", to_level="L2"
        )
    )
    rejected = await _svc(db_session).reject(
        esc.id, EscalationDecision(lock_version=int(esc.lock_version), approval_comment="驳回")
    )
    assert rejected.escalation_status == "REJECTED"
    with pytest.raises(AppError, match="状态非法转换"):
        await _svc(db_session).approve(
            esc.id,
            EscalationDecision(lock_version=int(rejected.lock_version), approval_comment="再试"),
        )


@pytest.mark.anyio
async def test_create_invalid_type_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="非法升级类型"):
        await _svc(db_session).create(
            EscalationCreate(
                ticket_id=ticket.id,
                escalation_reason="r",
                escalation_type="NOPE",
                to_level="L2",
            )
        )
