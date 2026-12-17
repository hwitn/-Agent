"""ServiceActionService 单测：动作 / 配件明细级联写入与成本计算。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.core.exceptions import AppError
from app.repositories.audit import AuditLogRepository
from app.schemas.tickets import ActionPartCreate, ServiceActionCreate
from app.services.actions import ServiceActionService

from tests.unit.services._ticket_seed import ADMIN, make_customer, make_staff, make_ticket


def _svc(db) -> ServiceActionService:
    return ServiceActionService(db, ADMIN)


@pytest.mark.anyio
async def test_create_with_parts_computes_costs(db_session) -> None:
    cid = await make_customer(db_session)
    staff_id = await make_staff(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    action = await _svc(db_session).create(
        ServiceActionCreate(
            ticket_id=ticket.id,
            staff_id=staff_id,
            action_type="REPAIR",
            description="更换电源",
            labor_cost=Decimal("50.00"),
            result="SUCCESS",
            parts=[
                ActionPartCreate(
                    part_code="P1", part_name="电源模块", quantity=2, unit_price=Decimal("10.00")
                )
            ],
        )
    )
    assert action.parts_cost == Decimal("20.00") and action.total_cost == Decimal("70.00")
    parts = await _svc(db_session).list_parts(action.id)
    assert len(parts) == 1 and parts[0].subtotal == Decimal("20.00")
    logs = await AuditLogRepository(db_session).list_by_entity("service_action", action.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_create_invalid_action_type_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="非法服务动作类型"):
        await _svc(db_session).create(ServiceActionCreate(ticket_id=ticket.id, action_type="NOPE"))


@pytest.mark.anyio
async def test_create_invalid_result_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    with pytest.raises(AppError, match="非法动作结果"):
        await _svc(db_session).create(
            ServiceActionCreate(ticket_id=ticket.id, action_type="REPAIR", result="NOPE")
        )


@pytest.mark.anyio
async def test_delete_excludes_from_list(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    svc = _svc(db_session)
    action = await svc.create(ServiceActionCreate(ticket_id=ticket.id, action_type="DIAGNOSE"))
    assert len(await svc.list_by_ticket(ticket.id)) == 1
    await svc.delete(action.id, int(action.lock_version))
    assert await svc.list_by_ticket(ticket.id) == []
