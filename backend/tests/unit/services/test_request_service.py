"""ServiceRequestService 单测：报障入库 / 关联工单 / 分诊。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError, NotFoundError
from app.repositories.audit import AuditLogRepository
from app.schemas.tickets import ServiceRequestCreate
from app.services.requests import ServiceRequestService

from tests.unit.services._ticket_seed import ADMIN, make_customer, make_ticket


def _svc(db) -> ServiceRequestService:
    return ServiceRequestService(db, ADMIN)


@pytest.mark.anyio
async def test_create_generates_request_no_and_audits(db_session) -> None:
    cid = await make_customer(db_session)
    req = await _svc(db_session).create(
        ServiceRequestCreate(customer_id=cid, channel="WEB", symptom="无法登录")
    )
    assert req.request_no.startswith("R") and req.request_status == "NEW"
    logs = await AuditLogRepository(db_session).list_by_entity("service_request", req.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_create_idempotent_by_key(db_session) -> None:
    cid = await make_customer(db_session)
    svc = _svc(db_session)
    a = await svc.create(
        ServiceRequestCreate(customer_id=cid, channel="WEB", symptom="x", idempotency_key="rk1")
    )
    b = await svc.create(
        ServiceRequestCreate(customer_id=cid, channel="PHONE", symptom="y", idempotency_key="rk1")
    )
    assert a.id == b.id and b.symptom == "x"


@pytest.mark.anyio
async def test_create_invalid_channel_fails(db_session) -> None:
    with pytest.raises(AppError, match="非法报障渠道"):
        await _svc(db_session).create(ServiceRequestCreate(channel="NOPE", symptom="x"))


@pytest.mark.anyio
async def test_link_ticket_and_relink_fails(db_session) -> None:
    cid = await make_customer(db_session)
    ticket = await make_ticket(db_session, customer_id=cid)
    ticket2 = await make_ticket(db_session, customer_id=cid, title="第二张")
    req = await _svc(db_session).create(
        ServiceRequestCreate(customer_id=cid, channel="WEB", symptom="x")
    )
    linked = await _svc(db_session).link_ticket(req.id, ticket.id)
    assert linked.ticket_id == ticket.id and linked.request_status == "TICKET_CREATED"
    with pytest.raises(AppError, match="不可重复关联"):
        await _svc(db_session).link_ticket(req.id, ticket2.id)


@pytest.mark.anyio
async def test_triage_is_idempotent(db_session) -> None:
    cid = await make_customer(db_session)
    req = await _svc(db_session).create(
        ServiceRequestCreate(customer_id=cid, channel="WEB", symptom="x")
    )
    first = await _svc(db_session).triage(req.id, int(req.lock_version))
    assert first.request_status == "TRIAGED"
    again = await _svc(db_session).triage(req.id, int(first.lock_version))
    assert again.lock_version == first.lock_version


@pytest.mark.anyio
async def test_get_by_request_no_404(db_session) -> None:
    with pytest.raises(NotFoundError):
        await _svc(db_session).get_by_request_no("R-NOT-EXIST")
