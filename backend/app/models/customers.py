"""客户、SLA 策略与服务合同模型（11.8 customers、11.9 sla_policies、11.10 service_contracts）。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin
from app.models.enums import ContractStatus, CustomerType


class Customer(Base, PKeyMixin, AuditMixin):
    """客户主数据（终端客户账号通过 users.customer_id 绑定实现数据级隔离）。"""

    __tablename__ = "customers"

    customer_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_type: Mapped[str] = mapped_column(
        String(16), default=CustomerType.ENTERPRISE.value, nullable=False
    )
    contact_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(128), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_source: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SlaPolicy(Base, PKeyMixin, AuditMixin):
    """SLA 策略（同一 contract_level + ticket_priority 唯一）。"""

    __tablename__ = "sla_policies"
    __table_args__ = (
        UniqueConstraint(
            "contract_level",
            "ticket_priority",
            name="uk_sla_policies_contract_level_ticket_priority",
        ),
    )

    policy_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    policy_name: Mapped[str] = mapped_column(String(64), nullable=False)
    contract_level: Mapped[str] = mapped_column(String(16), nullable=False)
    ticket_priority: Mapped[str] = mapped_column(String(16), nullable=False)
    first_response_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    warning_threshold: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.8"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ServiceContract(Base, PKeyMixin, AuditMixin):
    """服务合同（覆盖范围 coverage_scope 为 JSON 白名单，用于合同外服务校验）。"""

    __tablename__ = "service_contracts"
    __table_args__ = (
        Index("idx_service_contracts_customer_status", "customer_id", "contract_status"),
        Index("idx_service_contracts_end_date", "end_date"),
    )

    contract_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("customers.id", name="fk_service_contracts_customer_id_customers"),
        nullable=False,
    )
    product_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("products.id", name="fk_service_contracts_product_id_products"),
        nullable=True,
    )
    contract_level: Mapped[str] = mapped_column(String(16), nullable=False)
    contract_status: Mapped[str] = mapped_column(
        String(16), default=ContractStatus.DRAFT.value, nullable=False
    )
    sla_policy_id: Mapped[int | None] = mapped_column(
        PK_BIGINT,
        ForeignKey("sla_policies.id", name="fk_service_contracts_sla_policy_id_sla_policies"),
        nullable=True,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    coverage_scope: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    max_tickets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
