"""TicketMessageService 单测：工单消息写入与校验。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError
from app.repositories.audit import AuditLogRepository
from app.schemas.tickets import TicketMessageCreate
from app.services.messages import TicketMessageService

from tests.unit.services._ticket_seed import ADMIN, make_customer, make_ticket


def _svc(db) -> TicketMessageService:
    return TicketMessageService(db, ADMIN)


@pytest.mark.anyio
async def test_create_message_and_audit(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    msg = await _svc(db_session).create(
        TicketMessageCreate(
            ticket_id=ticket.id,
            sender_type="AGENT",
            sender_id=1,
            content="您好，请问问题出现多久了？",
            message_type="TEXT",
        )
    )
    assert msg.id is not None and msg.is_internal is False
    logs = await AuditLogRepository(db_session).list_by_entity("ticket_message", msg.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_invalid_sender_type_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="非法发送者类型"):
        await _svc(db_session).create(
            TicketMessageCreate(ticket_id=ticket.id, sender_type="NOPE", content="x")
        )


@pytest.mark.anyio
async def test_invalid_message_type_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="非法消息类型"):
        await _svc(db_session).create(
            TicketMessageCreate(
                ticket_id=ticket.id, sender_type="STAFF", content="x", message_type="NOPE"
            )
        )


@pytest.mark.anyio
async def test_list_by_ticket(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    svc = _svc(db_session)
    await svc.create(
        TicketMessageCreate(ticket_id=ticket.id, sender_type="CUSTOMER", content="第一条")
    )
    await svc.create(
        TicketMessageCreate(
            ticket_id=ticket.id, sender_type="AGENT", content="第二条", is_internal=True
        )
    )
    msgs = await svc.list_by_ticket(ticket.id)
    assert len(msgs) == 2
