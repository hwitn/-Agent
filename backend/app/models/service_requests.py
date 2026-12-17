"""服务请求 / 报障原始记录模型（11.11 service_requests）。

与 service_tickets 构成循环引用（request.ticket_id ↔ ticket.request_id），
ticket_id 侧加 ``use_alter=True``，建表后再补 FK 约束。
"""

from sqlalchemy import Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, AuditMixin, Base, PKeyMixin
from app.models.enums import RequestStatus


class ServiceRequest(Base, PKeyMixin, AuditMixin):
    """客户报障原始入口记录，可衍生 0 或 1 条工单。"""

    __tablename__ = "service_requests"
    __table_args__ = (
        Index("idx_service_requests_customer_created", "customer_id", "created_at"),
        Index("idx_service_requests_request_status", "request_status"),
    )

    request_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("customers.id", name="fk_service_requests_customer_id_customers"),
        nullable=True,
    )
    product_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("products.id", name="fk_service_requests_product_id_products"),
        nullable=True,
    )
    contract_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey(
            "service_contracts.id", name="fk_service_requests_contract_id_service_contracts"
        ),
        nullable=True,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    symptom: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(16), nullable=True)
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_major_fault: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    request_status: Mapped[str] = mapped_column(
        String(16), default=RequestStatus.NEW.value, nullable=False
    )
    ticket_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey(
            "service_tickets.id",
            name="fk_service_requests_ticket_id_service_tickets",
            use_alter=True,
        ),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
