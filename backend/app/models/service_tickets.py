"""服务工单核心表与工单消息模型（11.12 service_tickets、11.13 ticket_messages）。"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin
from app.models.enums import (
    MessageType,
    TicketStatus,
)


class ServiceTicket(Base, PKeyMixin, AuditMixin):
    """服务工单（核心表）。当前派单通过 ticket_assignments.is_current 标识。"""

    __tablename__ = "service_tickets"
    __table_args__ = (
        Index("idx_service_tickets_status_priority", "ticket_status", "ticket_priority"),
        Index("idx_service_tickets_customer_created", "customer_id", "created_at"),
        Index("idx_service_tickets_staff_status", "assigned_staff_id", "ticket_status"),
        Index("idx_service_tickets_sla_due_at", "sla_due_at"),
    )

    ticket_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("customers.id", name="fk_service_tickets_customer_id_customers"),
        nullable=False,
    )
    product_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("products.id", name="fk_service_tickets_product_id_products"),
        nullable=True,
    )
    contract_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_contracts.id", name="fk_service_tickets_contract_id_service_contracts"),
        nullable=True,
    )
    request_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_requests.id", name="fk_service_tickets_request_id_service_requests"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    ticket_priority: Mapped[str] = mapped_column(String(16), nullable=False)
    ticket_status: Mapped[str] = mapped_column(
        String(24), default=TicketStatus.OPEN.value, nullable=False
    )
    is_major_fault: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assigned_staff_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("staff.id", name="fk_service_tickets_assigned_staff_id_staff"),
        nullable=True,
    )
    sla_policy_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("sla_policies.id", name="fk_service_tickets_sla_policy_id_sla_policies"),
        nullable=True,
    )
    first_response_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    sla_due_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    sla_warned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    need_confirmation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    confirmation_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    reopen_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)


class TicketMessage(Base, PKeyMixin, AuditMixin):
    """工单消息 / 沟通记录（消息不可编辑，追加为主；保留审计字段）。"""

    __tablename__ = "ticket_messages"
    __table_args__ = (Index("idx_ticket_messages_ticket_created", "ticket_id", "created_at"),)

    ticket_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("service_tickets.id", name="fk_ticket_messages_ticket_id_service_tickets"),
        nullable=False,
    )
    sender_type: Mapped[str] = mapped_column(String(16), nullable=False)
    sender_id: Mapped[int | None] = mapped_column(PK_BIGINT, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    message_type: Mapped[str] = mapped_column(
        String(16), default=MessageType.TEXT.value, nullable=False
    )
    attachment_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    related_tool_event_id: Mapped[int | None] = mapped_column(PK_BIGINT, nullable=True)
