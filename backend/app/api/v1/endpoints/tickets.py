"""工单域工具端点（阶段 3f，Agent 编排用）。

路径对齐阶段3.md 工具清单：``/tickets`` 下挂载创建 / 派单 / 服务动作 /
升级 / 请求确认 / 重开 / 关闭 / SLA 查询 / 处理人推荐。写操作的幂等与
状态流转校验由 Service 层负责，本层仅做权限门控与薄包装。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_db, get_idempotency_key, require_roles
from app.core.constants import RoleCode
from app.core.logging import get_trace_id
from app.core.response import ApiResponse, success
from app.schemas.tickets import (
    EscalationCreate,
    RequestConfirmation,
    ServiceActionCreate,
    TicketAssign,
    TicketClose,
    TicketCreate,
    TicketReopen,
    TicketStateChange,
)
from app.services.actions import ServiceActionService
from app.services.audit import snapshot
from app.services.dispatch import DispatchRecommendationService
from app.services.escalations import EscalationService
from app.services.tickets import TicketService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.schemas.auth import Principal

router = APIRouter()


@router.post(
    "",
    response_model=ApiResponse[Any],
    summary="创建工单",
    description="从已分类报障请求创建工单；支持幂等键去重。",
)
async def create_ticket(
    body: TicketCreate,
    idempotency_key: str | None = Depends(get_idempotency_key),
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK,
            RoleCode.AGENT,
            RoleCode.TECH_LEAD,
            RoleCode.ADMIN,
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if body.idempotency_key is None and idempotency_key is not None:
        body = body.model_copy(update={"idempotency_key": idempotency_key})
    ticket = await TicketService(session, principal).create(body)
    return success(snapshot(ticket), trace_id=get_trace_id())


@router.post(
    "/{ticket_id}/assign",
    response_model=ApiResponse[Any],
    summary="派单",
    description="将工单指派给处理人并更新工单状态，带乐观锁校验。",
)
async def assign_ticket(
    ticket_id: int,
    body: TicketAssign,
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK, RoleCode.TECH_LEAD, RoleCode.ADMIN, RoleCode.AGENT
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ticket = await TicketService(session, principal).assign(ticket_id, body)
    return success(snapshot(ticket), trace_id=get_trace_id())


@router.post(
    "/{ticket_id}/actions",
    response_model=ApiResponse[Any],
    summary="记录服务动作",
    description="登记一次现场 / 远程服务动作（上门、备件更换等）。",
)
async def record_service_action(
    ticket_id: int,
    body: ServiceActionCreate,
    principal: Principal = Depends(
        require_roles(RoleCode.FIELD_ENGINEER, RoleCode.SERVICE_DESK)
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    action = await ServiceActionService(session, principal).create(body)
    return success(snapshot(action), trace_id=get_trace_id())


@router.post(
    "/{ticket_id}/escalations",
    response_model=ApiResponse[Any],
    summary="升级工单",
    description="发起工单升级（二线 / 厂商），记录升级原因与目标级别。",
)
async def escalate_ticket(
    ticket_id: int,
    body: EscalationCreate,
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK,
            RoleCode.FIELD_ENGINEER,
            RoleCode.TECH_LEAD,
            RoleCode.AGENT,
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    escalation = await EscalationService(session, principal).create(body)
    return success(snapshot(escalation), trace_id=get_trace_id())


@router.post(
    "/{ticket_id}/confirm",
    response_model=ApiResponse[Any],
    summary="请求客户确认",
    description="服务完成后将工单置为待客户确认，带乐观锁校验。",
)
async def request_customer_confirmation(
    ticket_id: int,
    body: RequestConfirmation,
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK, RoleCode.FIELD_ENGINEER, RoleCode.AGENT
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    payload = TicketStateChange(lock_version=body.lock_version, reason=body.reason)
    ticket = await TicketService(session, principal).request_confirmation(
        ticket_id, payload
    )
    return success(snapshot(ticket), trace_id=get_trace_id())


@router.post(
    "/{ticket_id}/reopen",
    response_model=ApiResponse[Any],
    summary="重开工单",
    description="仅已关闭工单可重开，带乐观锁校验。",
)
async def reopen_ticket(
    ticket_id: int,
    body: TicketReopen,
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK, RoleCode.TECH_LEAD, RoleCode.ADMIN, RoleCode.AGENT
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ticket = await TicketService(session, principal).reopen(ticket_id, body)
    return success(snapshot(ticket), trace_id=get_trace_id())


@router.post(
    "/{ticket_id}/close",
    response_model=ApiResponse[Any],
    summary="关闭工单",
    description="关闭工单；需先通过客户确认（若工单要求确认），带乐观锁校验。",
)
async def close_ticket(
    ticket_id: int,
    body: TicketClose,
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK, RoleCode.TECH_LEAD, RoleCode.ADMIN, RoleCode.AGENT
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ticket = await TicketService(session, principal).close(ticket_id, body)
    return success(snapshot(ticket), trace_id=get_trace_id())


@router.get(
    "/{ticket_id}/sla",
    response_model=ApiResponse[Any],
    summary="查询 SLA 时限",
    description="返回工单 SLA 剩余时限与是否超时，并回填合同等级。",
)
async def check_sla_deadline(
    ticket_id: int,
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK,
            RoleCode.TECH_LEAD,
            RoleCode.QUALITY,
            RoleCode.ADMIN,
            RoleCode.AGENT,
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await TicketService(session, principal).check_sla(ticket_id)
    return success(result, trace_id=get_trace_id())


@router.get(
    "/{ticket_id}/recommend-assignee",
    response_model=ApiResponse[Any],
    summary="推荐处理人",
    description="基于工单类别 / 产品 / 区域推荐在线工程师，按在途工单负载升序返回。",
)
async def recommend_assignee(
    ticket_id: int,
    category: str | None = Query(default=None),
    product_id: int | None = Query(default=None),
    region: str | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=20),
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK, RoleCode.TECH_LEAD, RoleCode.ADMIN, RoleCode.AGENT
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await DispatchRecommendationService(
        session, principal
    ).recommend_for_ticket(
        ticket_id,
        category=category,
        product_id=product_id,
        region=region,
        limit=limit,
    )
    return success(result, trace_id=get_trace_id())
