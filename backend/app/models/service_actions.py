"""服务动作与配件明细模型（11.15 service_actions、11.16 service_action_parts）。"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin


class ServiceAction(Base, PKeyMixin, AuditMixin):
    """服务动作记录（一条工单可有多条动作）。"""

    __tablename__ = "service_actions"
    __table_args__ = (Index("idx_service_actions_ticket_created", "ticket_id", "created_at"),)

    ticket_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_tickets.id", name="fk_service_actions_ticket_id_service_tickets"),
        nullable=False,
    )
    staff_id: Mapped[int | None] = mapped_column(
        PK_BIGINT, ForeignKey("staff.id", name="fk_service_actions_staff_id_staff"), nullable=True
    )
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    labor_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    parts_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    evidence_paths: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)


class ServiceActionPart(Base, PKeyMixin, AuditMixin):
    """服务动作配件明细（subtotal = quantity × unit_price，冗余便于统计）。"""

    __tablename__ = "service_action_parts"
    __table_args__ = (Index("idx_service_action_parts_action_id", "service_action_id"),)

    service_action_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey(
            "service_actions.id", name="fk_service_action_parts_service_action_id_service_actions"
        ),
        nullable=False,
    )
    part_code: Mapped[str] = mapped_column(String(64), nullable=False)
    part_name: Mapped[str] = mapped_column(String(128), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    warranty: Mapped[str | None] = mapped_column(String(16), nullable=True)
