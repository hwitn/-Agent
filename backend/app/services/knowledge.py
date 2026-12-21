"""知识检索 Service（Dev_B 域，阶段 3f / 工具 4：search_support_knowledge）。

阶段 4（RAG）前提供元数据级检索：按产品 / 类型 / 关键词过滤已发布文章，返回
文章元数据列表。向量检索（块 4 Chroma 混合召回）接入后在本方法内扩展，不改变
对外签名，Agent 工具层无感升级。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode
from app.models.enums import KnowledgeStatus, KnowledgeType
from app.models.knowledge import KnowledgeArticle
from app.repositories.knowledge import KnowledgeArticleRepository
from app.services.base import BaseService

if TYPE_CHECKING:
    import builtins

    from app.schemas.auth import Principal


def _enum_values(enum_cls: type[Any]) -> set[str]:
    return {e.value for e in enum_cls}


class KnowledgeService(BaseService["KnowledgeArticle"]):
    """知识文章检索服务（只读）。"""

    def __init__(self, session: Any, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = KnowledgeArticleRepository(session)

    async def search(
        self,
        *,
        product_id: int | None = None,
        keyword: str | None = None,
        knowledge_type: str | None = None,
        limit: int = 20,
    ) -> builtins.list[KnowledgeArticle]:
        """检索已发布知识文章；关键词命中标题或摘要。"""
        if knowledge_type is not None and knowledge_type not in _enum_values(KnowledgeType):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法知识类型: {knowledge_type}")
        filters: list[Any] = [
            KnowledgeArticle.knowledge_status == KnowledgeStatus.PUBLISHED.value,
            KnowledgeArticle.is_deleted.is_(False),
        ]
        if product_id is not None:
            filters.append(KnowledgeArticle.product_id == product_id)
        if knowledge_type:
            filters.append(KnowledgeArticle.knowledge_type == knowledge_type)
        if keyword:
            like = f"%{keyword}%"
            filters.append(
                or_(
                    KnowledgeArticle.title.ilike(like),
                    KnowledgeArticle.summary.ilike(like),
                )
            )
        result = await self._repo.list(page=1, page_size=limit, filters=filters)
        return list(result.items)
