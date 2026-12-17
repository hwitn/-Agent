"""工单升级记录模型（11.17 ticket_escalations）。"""

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin
from app.models.enums import EscalationStatus


class TicketEscalation(Base, PKeyMixin, AuditMixin):
    """工单升级记录（审批拒绝 / 超时保留意见，不得默认批准，需求 11.4）。"""

    __tablename__ = "ticket_escalations"
    __table_args__ = (Index("idx_ticket_escalations_ticket_created", "ticket_id", "created_at"),)

    ticket_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_tickets.id", name="fk_ticket_escalations_ticket_id_service_tickets"),
        nullable=False,
    )
    escalation_reason: Mapped[str] = mapped_column(String(255), nullable=False)
    escalation_type: Mapped[str] = mapped_column(String(16), nullable=False)
    from_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_level: Mapped[str] = mapped_column(String(32), nullable=False)
    escalation_status: Mapped[str] = mapped_column(
        String(16), default=EscalationStatus.REQUESTED.value, nullable=False
    )
    requested_by: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("users.id", name="fk_ticket_escalations_approved_by_users"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    approval_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
