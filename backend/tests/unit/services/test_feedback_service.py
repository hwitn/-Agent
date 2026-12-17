"""FeedbackService 单测：回访记录 + 未解决自动重开工单。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError
from app.repositories.audit import AuditLogRepository
from app.schemas.tickets import (
    FeedbackCreate,
    TicketAssign,
    TicketClose,
    TicketStateChange,
    TicketTriage,
)
from app.services.feedbacks import FeedbackService
from app.services.tickets import TicketService

from tests.unit.services._ticket_seed import ADMIN, make_customer, make_staff, make_ticket


def _svc(db) -> FeedbackService:
    return FeedbackService(db, ADMIN)


async def _close_ticket(db, ticket, staff_id: int):
    svc = TicketService(db, ADMIN)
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
    return await svc.close(ticket.id, TicketClose(lock_version=int(t.lock_version)))


@pytest.mark.anyio
async def test_resolved_feedback_keeps_ticket_closed(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    await _close_ticket(db_session, ticket, staff_id)
    fb = await _svc(db_session).create(
        FeedbackCreate(
            ticket_id=ticket.id,
            customer_id=cid,
            rating=5,
            resolved=True,
            feedback_source="CONFIRMATION",
        )
    )
    assert fb.id is not None
    refreshed = await TicketService(db_session, ADMIN).get(ticket.id)
    assert refreshed.ticket_status == "CLOSED"
    logs = await AuditLogRepository(db_session).list_by_entity("customer_feedback", fb.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_unresolved_feedback_reopens_closed_ticket(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    await _close_ticket(db_session, ticket, staff_id)
    await _svc(db_session).create(
        FeedbackCreate(
            ticket_id=ticket.id,
            customer_id=cid,
            rating=2,
            resolved=False,
            comment="问题未解决",
            feedback_source="REVIEW",
        )
    )
    refreshed = await TicketService(db_session, ADMIN).get(ticket.id)
    assert refreshed.ticket_status == "IN_PROGRESS" and refreshed.reopen_count == 1


@pytest.mark.anyio
async def test_unresolved_feedback_on_in_progress_does_not_reopen(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid, need_confirmation=False)
    svc = TicketService(db_session, ADMIN)
    t = await svc.triage(
        ticket.id,
        TicketTriage(
            lock_version=int(ticket.lock_version), category="FAULT", ticket_priority="HIGH"
        ),
    )
    t = await svc.assign(
        ticket.id, TicketAssign(to_staff_id=staff_id, lock_version=int(t.lock_version))
    )
    await svc.start_progress(ticket.id, TicketStateChange(lock_version=int(t.lock_version)))
    await _svc(db_session).create(
        FeedbackCreate(
            ticket_id=ticket.id, customer_id=cid, rating=3, resolved=False, comment="继续观察"
        )
    )
    refreshed = await TicketService(db_session, ADMIN).get(ticket.id)
    assert refreshed.ticket_status == "IN_PROGRESS" and refreshed.reopen_count == 0


@pytest.mark.anyio
async def test_invalid_feedback_source_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="非法反馈来源"):
        await _svc(db_session).create(
            FeedbackCreate(
                ticket_id=ticket.id,
                customer_id=cid,
                rating=4,
                feedback_source="NOPE",
            )
        )
