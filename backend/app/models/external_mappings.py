"""内部 / 外部 ID 映射模型（11.23 external_id_mappings）。

映射可更新，含公共审计字段（区别于仅追加表）。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin


class ExternalIdMapping(Base, PKeyMixin, AuditMixin):
    """内部 / 外部 ID 映射，支撑外部系统对接。"""

    __tablename__ = "external_id_mappings"
    __table_args__ = (
        UniqueConstraint(
            "external_source",
            "external_type",
            "external_id",
            name="uk_external_id_mappings_source_type_id",
        ),
        Index("idx_external_id_mappings_internal", "internal_type", "internal_id"),
    )

    internal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    internal_id: Mapped[int] = mapped_column(PK_BIGINT, nullable=False)
    external_source: Mapped[str] = mapped_column(String(64), nullable=False)
    external_type: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    mapping_meta: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
