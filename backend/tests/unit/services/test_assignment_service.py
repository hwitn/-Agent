"""AssignmentService 单测：派单状态机 + 追加表受控例外。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError
from app.repositories.assignments import AssignmentRepository
from app.repositories.audit import AuditLogRepository
from app.schemas.tickets import (
    AssignmentCreate,
    AssignmentReject,
    AssignmentTransfer,
    TicketTriage,
)
from app.services.assignments import AssignmentService
from app.services.tickets import TicketService

from tests.unit.services._ticket_seed import (
    ADMIN,
    make_customer,
    make_staff,
    make_ticket,
)


def _svc(db) -> AssignmentService:
    return AssignmentService(db, ADMIN)


async def _triaged_ticket(db, staff_id: int):
    cid = await make_customer(db)
    ticket = await make_ticket(db, customer_id=cid, need_confirmation=False)
    svc = TicketService(db, ADMIN)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    return ticket, int(t.lock_version)


@pytest.mark.anyio
async def test_create_transitions_ticket_to_assigned(db_session) -> None:
    staff_id = await make_staff(db_session)
    ticket, _version = await _triaged_ticket(db_session, staff_id)
    assignment = await _svc(db_session).create(
        AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_id, reason="自动派单")
    )
    assert assignment.assignment_status == "PENDING" and assignment.is_current is True
    refreshed = await TicketService(db_session, ADMIN).get(ticket.id)
    assert refreshed.ticket_status == "ASSIGNED"
    logs = await AuditLogRepository(db_session).list_by_entity("assignment", assignment.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_create_idempotent_same_active_staff(db_session) -> None:
    staff_id = await make_staff(db_session)
    ticket, _ = await _triaged_ticket(db_session, staff_id)
    first = await _svc(db_session).create(
        AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_id)
    )
    second = await _svc(db_session).create(
        AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_id)
    )
    assert first.id == second.id
    rows = await AssignmentRepository(db_session).list_by_ticket_id(ticket.id)
    assert len(rows) == 1


@pytest.mark.anyio
async def test_accept_sets_accepted_at_and_is_idempotent(db_session) -> None:
    staff_id = await make_staff(db_session)
    ticket, _ = await _triaged_ticket(db_session, staff_id)
    a = await _svc(db_session).create(AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_id))
    accepted = await _svc(db_session).accept(a.id)
    assert accepted.assignment_status == "ACCEPTED" and accepted.accepted_at is not None
    again = await _svc(db_session).accept(a.id)
    assert again.id == accepted.id and again.accepted_at == accepted.accepted_at


@pytest.mark.anyio
async def test_reject_then_accept_invalid(db_session) -> None:
    staff_id = await make_staff(db_session)
    ticket, _ = await _triaged_ticket(db_session, staff_id)
    a = await _svc(db_session).create(AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_id))
    rejected = await _svc(db_session).reject(a.id, AssignmentReject(reject_reason="手头已满"))
    assert rejected.assignment_status == "REJECTED" and rejected.rejected_at is not None
    with pytest.raises(AppError, match="状态非法转换"):
        await _svc(db_session).accept(a.id)


@pytest.mark.anyio
async def test_transfer_switches_current_and_syncs_ticket(db_session) -> None:
    staff_a = await make_staff(db_session, "ST01")
    staff_b = await make_staff(db_session, "ST02")
    ticket, _ = await _triaged_ticket(db_session, staff_a)
    a = await _svc(db_session).create(AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_a))
    await _svc(db_session).accept(a.id)
    new_assignment = await _svc(db_session).transfer(
        a.id, AssignmentTransfer(to_staff_id=staff_b, reason="转派")
    )
    assert new_assignment.to_staff_id == staff_b and new_assignment.is_current is True
    old = await AssignmentRepository(db_session).get_or_404(a.id)
    assert old.assignment_status == "TRANSFERRED" and old.is_current is False
    refreshed = await TicketService(db_session, ADMIN).get(ticket.id)
    assert refreshed.assigned_staff_id == staff_b


@pytest.mark.anyio
async def test_complete_from_pending_invalid(db_session) -> None:
    staff_id = await make_staff(db_session)
    ticket, _ = await _triaged_ticket(db_session, staff_id)
    a = await _svc(db_session).create(AssignmentCreate(ticket_id=ticket.id, to_staff_id=staff_id))
    with pytest.raises(AppError, match="状态非法转换"):
        await _svc(db_session).complete(a.id)
