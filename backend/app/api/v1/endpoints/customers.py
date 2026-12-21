"""客户域工具端点（阶段 3f，Agent 编排用）。

仅暴露 Agent 工具所需的薄端点：权限门控在本层（``require_roles``），
业务逻辑下沉 Service；不直连任何 Model。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_db, require_roles
from app.core.constants import RoleCode
from app.core.exceptions import NotFoundError
from app.core.logging import get_trace_id
from app.core.response import ApiResponse, success
from app.services.customers import CustomerService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.schemas.auth import Principal

router = APIRouter()


@router.get(
    "/identify",
    response_model=ApiResponse[Any],
    summary="客户识别",
    description=(
        "按客户编码 / 联系电话 / 合同编号 / 客户名称识别客户，命中后返回客户"
        "基本信息及其名下合同列表。"
    ),
)
async def identify_customer(
    customer_no: str | None = Query(default=None),
    contact_phone: str | None = Query(default=None),
    contract_no: str | None = Query(default=None),
    customer_name: str | None = Query(default=None),
    principal: Principal = Depends(
        require_roles(
            RoleCode.SERVICE_DESK, RoleCode.AGENT, RoleCode.ADMIN, RoleCode.QUALITY
        )
    ),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await CustomerService(session, principal).identify(
        customer_no=customer_no,
        contact_phone=contact_phone,
        contract_no=contract_no,
        customer_name=customer_name,
    )
    if result is None:
        raise NotFoundError("未识别到客户，请补充有效的识别信息")
    return success(result, trace_id=get_trace_id())
