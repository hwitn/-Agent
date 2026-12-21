"""服务请求 / 报障域工具端点（阶段 3f，Agent 编排用）。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_db, get_idempotency_key, require_roles
from app.core.constants import RoleCode
from app.core.logging import get_trace_id
from app.core.response import ApiResponse, success
from app.schemas.tickets import (  # noqa: TC001  FastAPI 运行时需解析 body 注解
    RequestClassify,
    ServiceRequestCreate,
)
from app.services.audit import snapshot
from app.services.requests import ServiceRequestService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.schemas.auth import Principal

router = APIRouter()


@router.post(
    "",
    response_model=ApiResponse[Any],
    summary="报障入库",
    description="登记客户报障原始请求，可后续衍生工单；支持幂等键去重。",
)
async def create_service_request(
    body: ServiceRequestCreate,
    idempotency_key: str | None = Depends(get_idempotency_key),
    principal: Principal = Depends(
        require_roles(RoleCode.SERVICE_DESK, RoleCode.AGENT, RoleCode.ADMIN)
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if body.idempotency_key is None and idempotency_key is not None:
        body = body.model_copy(update={"idempotency_key": idempotency_key})
    request = await ServiceRequestService(session, principal).create(body)
    return success(snapshot(request), trace_id=get_trace_id())


@router.post(
    "/{request_id}/classify",
    response_model=ApiResponse[Any],
    summary="服务请求分类",
    description="为报障请求判定类别与优先级，状态置为 TRIAGED，带乐观锁校验。",
)
async def classify_service_request(
    request_id: int,
    body: RequestClassify,
    principal: Principal = Depends(
        require_roles(RoleCode.SERVICE_DESK, RoleCode.TECH_LEAD, RoleCode.AGENT)
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    request = await ServiceRequestService(session, principal).classify(
        request_id, body.category, body.priority, body.lock_version
    )
    return success(snapshot(request), trace_id=get_trace_id())
