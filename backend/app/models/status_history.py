"""工单状态变更历史模型（11.20 ticket_status_history，仅追加表）。

禁止 UPDATE / DELETE；仅含 ``id``、``created_at``、``created_by``。
``ticket_id`` 不建外键（解耦，避免历史表写放大受工单表约束影响）。
"""

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, AppendOnlyMixin, Base, PKeyMixin


class TicketStatusHistory(Base, PKeyMixin, AppendOnlyMixin):
    """工单状态变更历史。"""

    __tablename__ = "ticket_status_history"
    __table_args__ = (Index("idx_ticket_status_history_ticket_created", "ticket_id", "created_at"),)

    ticket_id: Mapped[int] = mapped_column(PK_BIGINT, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    changed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    change_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    related_escalation_id: Mapped[int | None] = mapped_column(PK_BIGINT, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
