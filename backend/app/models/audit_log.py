"""业务审计日志模型（11.21 audit_log，仅追加表）。

记录所有关键业务操作，禁止 UPDATE / DELETE。
"""

from typing import Any

from sqlalchemy import JSON, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, AppendOnlyMixin, Base, PKeyMixin


class AuditLog(Base, PKeyMixin, AppendOnlyMixin):
    """业务审计日志。"""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("idx_audit_log_entity", "entity_type", "entity_id", "created_at"),
        Index("idx_audit_log_trace_id", "trace_id"),
    )

    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(PK_BIGINT, nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    operator: Mapped[str] = mapped_column(String(64), nullable=False)
    before_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    after_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
