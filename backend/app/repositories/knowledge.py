"""知识文章元数据 Repository（Dev_B 域）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.enums import KnowledgeStatus
from app.models.knowledge import KnowledgeArticle
from app.repositories.base import BaseRepository


class KnowledgeArticleRepository(BaseRepository[KnowledgeArticle]):
    model = KnowledgeArticle

    async def get_by_article_code(self, article_code: str) -> KnowledgeArticle | None:
        stmt = (
            select(KnowledgeArticle)
            .where(KnowledgeArticle.article_code == article_code)
            .where(KnowledgeArticle.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def list_published_by_product(self, product_id: int) -> list[KnowledgeArticle]:
        stmt = (
            select(KnowledgeArticle)
            .where(KnowledgeArticle.product_id == product_id)
            .where(KnowledgeArticle.knowledge_status == KnowledgeStatus.PUBLISHED.value)
            .where(KnowledgeArticle.is_deleted.is_(False))
            .order_by(KnowledgeArticle.updated_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
