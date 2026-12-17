"""客户 / SLA 策略 / 服务合同 DTO（请求入参，Service 与 API 层共用）。"""

from __future__ import annotations

from datetime import date, datetime  # noqa: TC003  # pydantic 运行时需解析前向引用
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class CustomerCreate(BaseModel):
    customer_no: str = Field(min_length=2, max_length=32)
    customer_name: str = Field(min_length=1, max_length=128)
    customer_type: str | None = Field(default=None, max_length=16)
    contact_name: str | None = Field(default=None, max_length=64)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: str | None = Field(default=None, max_length=128)
    region: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    industry: str | None = Field(default=None, max_length=64)
    is_verified: bool = False
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)


class CustomerUpdate(BaseModel):
    lock_version: int
    customer_name: str | None = Field(default=None, max_length=128)
    contact_name: str | None = Field(default=None, max_length=64)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: str | None = Field(default=None, max_length=128)
    region: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    industry: str | None = Field(default=None, max_length=64)
    is_verified: bool | None = None
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)


class SlaPolicyCreate(BaseModel):
    policy_code: str = Field(min_length=2, max_length=32)
    policy_name: str = Field(min_length=1, max_length=64)
    contract_level: str = Field(min_length=1, max_length=16)
    ticket_priority: str = Field(min_length=1, max_length=16)
    first_response_minutes: int = Field(ge=0)
    resolution_minutes: int = Field(ge=0)
    warning_threshold: Decimal = Field(default=Decimal("0.8"), ge=0, le=1)
    is_active: bool = True


class SlaPolicyUpdate(BaseModel):
    lock_version: int
    policy_name: str | None = Field(default=None, max_length=64)
    first_response_minutes: int | None = Field(default=None, ge=0)
    resolution_minutes: int | None = Field(default=None, ge=0)
    warning_threshold: Decimal | None = Field(default=None, ge=0, le=1)
    is_active: bool | None = None


class ServiceContractCreate(BaseModel):
    contract_no: str = Field(min_length=2, max_length=32)
    customer_id: int
    product_id: int | None = None
    contract_level: str = Field(min_length=1, max_length=16)
    contract_status: str | None = Field(default=None, max_length=16)
    sla_policy_id: int | None = None
    start_date: date
    end_date: date
    coverage_scope: dict[str, Any] | None = None
    max_tickets: int | None = Field(default=None, ge=0)
    signed_at: datetime | None = None
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)


class ServiceContractUpdate(BaseModel):
    lock_version: int
    contract_status: str | None = Field(default=None, max_length=16)
    sla_policy_id: int | None = None
    end_date: date | None = None
    coverage_scope: dict[str, Any] | None = None
    max_tickets: int | None = Field(default=None, ge=0)
    signed_at: datetime | None = None
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)
