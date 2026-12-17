"""客户反馈 / 满意度回访模型（11.18 customer_feedbacks）。

``resolved=0`` 时触发工单重开流程（P04-T05）。
"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin


class CustomerFeedback(Base, PKeyMixin, AuditMixin):
    """客户反馈 / 满意度回访。"""

    __tablename__ = "customer_feedbacks"
    __table_args__ = (
        Index("idx_customer_feedbacks_ticket_id", "ticket_id"),
        Index("idx_customer_feedbacks_submitted_at", "submitted_at"),
    )

    ticket_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_tickets.id", name="fk_customer_feedbacks_ticket_id_service_tickets"),
        nullable=False,
    )
    customer_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("customers.id", name="fk_customer_feedbacks_customer_id_customers"),
        nullable=False,
    )
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    resolved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    requested_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
