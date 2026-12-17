"""工单派单记录模型（11.14 ticket_assignments，追加式历史）。

每次派单 / 转派新增一条记录，不覆盖；当前有效派单以 ``is_current=1`` 标识
（工单维度仅一条）。仅含 ``created_at/created_by``，无 updated 字段。
"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AppendOnlyMixin, Base, PKeyMixin
from app.models.enums import AssignmentStatus


class TicketAssignment(Base, PKeyMixin, AppendOnlyMixin):
    """工单派单记录。"""

    __tablename__ = "ticket_assignments"
    __table_args__ = (
        Index("idx_ticket_assignments_ticket_id", "ticket_id"),
        Index("idx_ticket_assignments_staff_status", "to_staff_id", "assignment_status"),
    )

    ticket_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_tickets.id", name="fk_ticket_assignments_ticket_id_service_tickets"),
        nullable=False,
    )
    from_staff_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("staff.id", name="fk_ticket_assignments_from_staff_id_staff"),
        nullable=True,
    )
    to_staff_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("staff.id", name="fk_ticket_assignments_to_staff_id_staff"),
        nullable=False,
    )
    assigned_by: Mapped[str] = mapped_column(String(64), nullable=False)
    assignment_status: Mapped[str] = mapped_column(
        String(16), default=AssignmentStatus.PENDING.value, nullable=False
    )
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
