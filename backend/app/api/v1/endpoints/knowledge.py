"""知识库工具端点（阶段 3f，Agent 编排用）。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_current_user, get_db
from app.core.logging import get_trace_id
from app.core.response import ApiResponse, success
from app.services.audit import snapshot
from app.services.knowledge import KnowledgeService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.schemas.auth import Principal

router = APIRouter()


@router.get(
    "/search",
    response_model=ApiResponse[Any],
    summary="检索支持知识",
    description="按产品 / 关键词 / 类型过滤已发布知识文章，返回元数据列表。",
)
async def search_support_knowledge(
    product_id: int | None = Query(default=None),
    keyword: str | None = Query(default=None),
    knowledge_type: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    articles = await KnowledgeService(session, principal).search(
        product_id=product_id,
        keyword=keyword,
        knowledge_type=knowledge_type,
        limit=limit,
    )
    return success([snapshot(article) for article in articles], trace_id=get_trace_id())
