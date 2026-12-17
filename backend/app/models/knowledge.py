"""知识文章元数据模型（11.19 knowledge_articles）。

原文与向量不存本表（向量走 Chroma，见 ADR-0003）；本表存元数据用于过滤与证据定位。
``content`` 存解析后纯文本，MySQL 建 FULLTEXT 索引（SQLite 回落为普通索引）。
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Date, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin
from app.models.enums import KnowledgeStatus


class KnowledgeArticle(Base, PKeyMixin, AuditMixin):
    """知识文章元数据。"""

    __tablename__ = "knowledge_articles"
    __table_args__ = (
        Index(
            "idx_knowledge_articles_product_type_status",
            "product_id",
            "knowledge_type",
            "knowledge_status",
        ),
        Index("idx_knowledge_articles_effective_to", "effective_to"),
        Index(
            "idx_knowledge_articles_fulltext",
            "title",
            "content",
            mysql_prefix="FULLTEXT",
        ),
    )

    article_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    knowledge_type: Mapped[str] = mapped_column(String(16), nullable=False)
    knowledge_status: Mapped[str] = mapped_column(
        String(16), default=KnowledgeStatus.DRAFT.value, nullable=False
    )
    product_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("products.id", name="fk_knowledge_articles_product_id_products"),
        nullable=True,
    )
    applicable_contract_levels: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str | None] = mapped_column(
        MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=True
    )
    summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    keywords: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    vector_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    indexed_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
