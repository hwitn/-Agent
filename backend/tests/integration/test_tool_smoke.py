"""阶段 3g：13 个工具 API 在真实 MySQL + 种子基线下的集成冒烟测试。

每个用例独享一份干净种子（function-scoped ``db_session`` 先清空再加载），断言覆盖：
鉴权门控（401/403）、只读查询（identify / knowledge / sla / recommend）、写操作
（报障入库 / 分类 / 创建工单 / 派单 / 服务动作 / 升级），以及状态机强约束下的
确认 / 关闭 / 重开（通过 DB 预编排到达合法前置态）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from app.core.exceptions import ErrorCode
from app.models.enums import TicketStatus
from app.models.service_tickets import ServiceTicket

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession

    from tests.integration.conftest import SeedRefs

BASE = "/api/v1"


def _data(resp: Any) -> Any:
    body = resp.json()
    assert body["code"] == 0, body
    return body["data"]


# ---------------- 鉴权门控 ----------------


@pytest.mark.asyncio
async def test_no_token_returns_401(client: AsyncClient) -> None:
    resp = await client.get(f"{BASE}/customers/identify", params={"customer_no": "CU20250001"})
    assert resp.status_code == 401
    assert resp.json()["code"] == ErrorCode.UNAUTHORIZED


@pytest.mark.asyncio
async def test_forbidden_role_returns_403(
    client: AsyncClient,
    auth_headers: Any,
    seed_refs: SeedRefs,
) -> None:
    headers = await auth_headers("ql_sun")
    payload = {
        "title": "集成测试-无权限工单",
        "customer_id": seed_refs.customer_id,
        "product_id": seed_refs.product_id,
        "contract_id": seed_refs.contract_id,
        "category": "FAULT",
        "ticket_priority": "HIGH",
        "need_confirmation": False,
    }
    resp = await client.post(f"{BASE}/tickets", json=payload, headers=headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == ErrorCode.FORBIDDEN


# ---------------- 工具 1：客户识别 ----------------


@pytest.mark.asyncio
async def test_identify_customer(client: AsyncClient, auth_headers: Any) -> None:
    headers = await auth_headers("sd_zhang")
    resp = await client.get(
        f"{BASE}/customers/identify", params={"customer_no": "CU20250001"}, headers=headers
    )
    data = _data(resp)
    assert data["customer"]["customer_no"] == "CU20250001"
    assert {c["contract_no"] for c in data["contracts"]} == {"CT2025-0001", "CT2025-0002"}


# ---------------- 工具 4：知识检索 ----------------


@pytest.mark.asyncio
async def test_search_knowledge(client: AsyncClient, auth_headers: Any) -> None:
    headers = await auth_headers("agent_bot")

    all_resp = await client.get(f"{BASE}/knowledge/search", headers=headers)
    assert len(_data(all_resp)) == 4

    x1_resp = await client.get(
        f"{BASE}/knowledge/search", params={"keyword": "X1"}, headers=headers
    )
    articles = _data(x1_resp)
    assert {a["article_code"] for a in articles} == {"KB-ACX1-FAQ-01", "KB-ACX1-MANUAL-01"}


# ---------------- 工具 2 / 3：报障入库 + 分类 ----------------


@pytest.mark.asyncio
async def test_create_and_classify_service_request(
    client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs
) -> None:
    headers = await auth_headers("sd_zhang")
    create_payload = {
        "customer_id": seed_refs.customer_id,
        "product_id": seed_refs.product_id,
        "contract_id": seed_refs.contract_id,
        "channel": "PHONE",
        "symptom": "设备开机无响应，指示灯不亮",
        "idempotency_key": "it-smoke-req-0001",
    }
    create_resp = await client.post(f"{BASE}/requests", json=create_payload, headers=headers)
    created = _data(create_resp)
    request_id = created["id"]
    assert created["request_no"]
    assert created["request_status"] == "NEW"

    classify_resp = await client.post(
        f"{BASE}/requests/{request_id}/classify",
        json={"lock_version": created["lock_version"], "category": "FAULT", "priority": "HIGH"},
        headers=headers,
    )
    classified = _data(classify_resp)
    assert classified["request_status"] == "TRIAGED"
    assert classified["category"] == "FAULT"
    assert classified["priority"] == "HIGH"


# ---------------- 工具 5：创建工单 ----------------


@pytest.mark.asyncio
async def test_create_ticket(client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs) -> None:
    headers = await auth_headers("agent_bot")
    payload = {
        "title": "集成测试-创建工单",
        "customer_id": seed_refs.customer_id,
        "product_id": seed_refs.product_id,
        "contract_id": seed_refs.contract_id,
        "category": "FAULT",
        "ticket_priority": "HIGH",
        "need_confirmation": False,
        "idempotency_key": "it-smoke-ticket-0001",
    }
    data = _data(await client.post(f"{BASE}/tickets", json=payload, headers=headers))
    assert data["ticket_no"]
    assert data["ticket_status"] == TicketStatus.OPEN.value
    assert data["sla_due_at"] is not None


# ---------------- 工具 6：派单 ----------------


@pytest.mark.asyncio
async def test_assign_demo_ticket(
    client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs
) -> None:
    headers = await auth_headers("sd_zhang")
    payload = {
        "to_staff_id": seed_refs.fe_zhao_staff_id,
        "reason": "集成测试改派",
        "lock_version": seed_refs.demo_ticket_lock_version,
    }
    data = _data(
        await client.post(
            f"{BASE}/tickets/{seed_refs.demo_ticket_id}/assign", json=payload, headers=headers
        )
    )
    assert data["assigned_staff_id"] == seed_refs.fe_zhao_staff_id


# ---------------- 工具 7：记录服务动作 ----------------


@pytest.mark.asyncio
async def test_record_service_action(
    client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs
) -> None:
    headers = await auth_headers("fe_wang")
    payload = {
        "ticket_id": seed_refs.demo_ticket_id,
        "staff_id": seed_refs.fe_wang_staff_id,
        "action_type": "DIAGNOSE",
        "description": "检测电源模块，初步判定供电异常",
        "result": "SUCCESS",
    }
    data = _data(
        await client.post(
            f"{BASE}/tickets/{seed_refs.demo_ticket_id}/actions", json=payload, headers=headers
        )
    )
    assert data["action_type"] == "DIAGNOSE"


# ---------------- 工具 8：升级工单 ----------------


@pytest.mark.asyncio
async def test_escalate_demo_ticket(
    client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs, db_session: AsyncSession
) -> None:
    headers = await auth_headers("sd_zhang")
    payload = {
        "ticket_id": seed_refs.demo_ticket_id,
        "escalation_reason": "疑难故障，需二线支持",
        "escalation_type": "MANUAL",
        "to_level": "L2",
    }
    _data(
        await client.post(
            f"{BASE}/tickets/{seed_refs.demo_ticket_id}/escalations", json=payload, headers=headers
        )
    )
    ticket = await db_session.get(ServiceTicket, seed_refs.demo_ticket_id)
    assert ticket is not None
    assert ticket.ticket_status == TicketStatus.ESCALATED.value


# ---------------- 工具 9：请求客户确认（状态机负向断言） ----------------


@pytest.mark.asyncio
async def test_request_confirmation_rejects_wrong_state(
    client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs
) -> None:
    headers = await auth_headers("sd_zhang")
    # 演示工单为 ASSIGNED，不可直接请求确认（须先 IN_PROGRESS）
    resp = await client.post(
        f"{BASE}/tickets/{seed_refs.demo_ticket_id}/confirm",
        json={"lock_version": seed_refs.demo_ticket_lock_version},
        headers=headers,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == ErrorCode.STATE_TRANSITION_INVALID


# ---------------- 工具 11：关闭工单（DB 预编排到 PENDING_CONFIRMATION） ----------------


@pytest.mark.asyncio
async def test_close_ticket(
    client: AsyncClient,
    auth_headers: Any,
    seed_refs: SeedRefs,
    db_session: AsyncSession,
) -> None:
    headers = await auth_headers("sd_zhang")
    create_payload = {
        "title": "集成测试-关闭工单",
        "customer_id": seed_refs.customer_id,
        "product_id": seed_refs.product_id,
        "contract_id": seed_refs.contract_id,
        "category": "FAULT",
        "ticket_priority": "MEDIUM",
        "need_confirmation": False,
        "idempotency_key": "it-smoke-close-0001",
    }
    created = _data(await client.post(f"{BASE}/tickets", json=create_payload, headers=headers))
    ticket_id = created["id"]

    ticket = await db_session.get(ServiceTicket, ticket_id)
    assert ticket is not None
    ticket.ticket_status = TicketStatus.PENDING_CONFIRMATION.value
    await db_session.commit()
    await db_session.refresh(ticket)

    data = _data(
        await client.post(
            f"{BASE}/tickets/{ticket_id}/close",
            json={"lock_version": ticket.lock_version, "closing_note": "集成测试关闭"},
            headers=headers,
        )
    )
    assert data["ticket_status"] == TicketStatus.CLOSED.value


# ---------------- 工具 10：重开工单（DB 预编排到 CLOSED） ----------------


@pytest.mark.asyncio
async def test_reopen_ticket(
    client: AsyncClient,
    auth_headers: Any,
    seed_refs: SeedRefs,
    db_session: AsyncSession,
) -> None:
    headers = await auth_headers("sd_zhang")
    create_payload = {
        "title": "集成测试-重开工单",
        "customer_id": seed_refs.customer_id,
        "product_id": seed_refs.product_id,
        "contract_id": seed_refs.contract_id,
        "category": "FAULT",
        "ticket_priority": "MEDIUM",
        "need_confirmation": False,
        "idempotency_key": "it-smoke-reopen-0001",
    }
    created = _data(await client.post(f"{BASE}/tickets", json=create_payload, headers=headers))
    ticket_id = created["id"]

    ticket = await db_session.get(ServiceTicket, ticket_id)
    assert ticket is not None
    ticket.ticket_status = TicketStatus.CLOSED.value
    ticket.confirmation_status = None
    await db_session.commit()
    await db_session.refresh(ticket)

    data = _data(
        await client.post(
            f"{BASE}/tickets/{ticket_id}/reopen",
            json={"lock_version": ticket.lock_version, "reopen_reason": "客户反馈问题复现"},
            headers=headers,
        )
    )
    assert data["ticket_status"] == TicketStatus.IN_PROGRESS.value
    assert data["reopen_count"] == 1


# ---------------- 工具 12 / 13：SLA 查询 + 处理人推荐 ----------------


@pytest.mark.asyncio
async def test_check_sla(client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs) -> None:
    headers = await auth_headers("sd_zhang")
    data = _data(
        await client.get(f"{BASE}/tickets/{seed_refs.demo_ticket_id}/sla", headers=headers)
    )
    assert data["ticket_no"] == "TKT-DEMO-0001"
    assert data["contract_level"] == "PREMIUM"
    assert data["sla_due_at"] is not None
    assert "is_overdue" in data


@pytest.mark.asyncio
async def test_recommend_assignee(
    client: AsyncClient, auth_headers: Any, seed_refs: SeedRefs
) -> None:
    headers = await auth_headers("sd_zhang")
    data = _data(
        await client.get(
            f"{BASE}/tickets/{seed_refs.demo_ticket_id}/recommend-assignee", headers=headers
        )
    )
    assert isinstance(data, list)
