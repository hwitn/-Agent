"""工单核心域 DTO（请求入参，Service 与 API 层共用）。

覆盖 13 个工具 API 的写操作入参：创建/更新工单、分诊、派单、开始处理、
请求确认、关闭、重开、取消、升级、记录服务动作、客户反馈、报障入库。
状态流转不通过通用 update 改 ``ticket_status``，必须走专用方法，由
``ticket_state_machine`` 集中校验。
"""

from __future__ import annotations

from datetime import datetime  # noqa: TC003  # pydantic 运行时需解析前向引用
from decimal import Decimal  # noqa: TC003  # pydantic 运行时需解析前向引用
from typing import Any

from pydantic import BaseModel, Field

# ---------------- 工单 ----------------


class TicketCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    customer_id: int
    product_id: int | None = None
    contract_id: int | None = None
    request_id: int | None = None
    category: str = Field(min_length=1, max_length=16)
    ticket_priority: str = Field(min_length=1, max_length=16)
    is_major_fault: bool = False
    source: str | None = Field(default=None, max_length=16)
    need_confirmation: bool = True
    idempotency_key: str | None = Field(default=None, max_length=64)


class TicketUpdate(BaseModel):
    lock_version: int
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    category: str | None = Field(default=None, max_length=16)
    ticket_priority: str | None = Field(default=None, max_length=16)
    is_major_fault: bool | None = None
    need_confirmation: bool | None = None


class TicketTriage(BaseModel):
    lock_version: int
    category: str = Field(min_length=1, max_length=16)
    ticket_priority: str = Field(min_length=1, max_length=16)
    is_major_fault: bool = False
    reason: str | None = Field(default=None, max_length=255)


class TicketAssign(BaseModel):
    to_staff_id: int
    from_staff_id: int | None = None
    reason: str | None = Field(default=None, max_length=255)
    lock_version: int


class TicketStateChange(BaseModel):
    """状态流转通用载荷（带理由与乐观锁）。"""

    lock_version: int
    reason: str | None = Field(default=None, max_length=255)


class TicketClose(BaseModel):
    lock_version: int
    closing_note: str | None = None
    reason: str | None = Field(default=None, max_length=255)


class TicketReopen(BaseModel):
    lock_version: int
    reopen_reason: str = Field(min_length=1, max_length=255)


# ---------------- 派单 ----------------


class AssignmentCreate(BaseModel):
    ticket_id: int
    to_staff_id: int
    from_staff_id: int | None = None
    reason: str | None = Field(default=None, max_length=255)


class AssignmentReject(BaseModel):
    reject_reason: str = Field(min_length=1, max_length=255)


class AssignmentTransfer(BaseModel):
    to_staff_id: int
    reason: str | None = Field(default=None, max_length=255)


# ---------------- 升级 ----------------


class EscalationCreate(BaseModel):
    ticket_id: int
    escalation_reason: str = Field(min_length=1, max_length=255)
    escalation_type: str = Field(min_length=1, max_length=16)
    from_level: str | None = Field(default=None, max_length=32)
    to_level: str = Field(min_length=1, max_length=32)


class EscalationDecision(BaseModel):
    lock_version: int
    approval_comment: str | None = None


# ---------------- 服务动作 / 配件 ----------------


class ActionPartCreate(BaseModel):
    part_code: str = Field(min_length=1, max_length=64)
    part_name: str = Field(min_length=1, max_length=128)
    quantity: int = Field(ge=1)
    unit_price: Decimal
    warranty: str | None = Field(default=None, max_length=16)


class ServiceActionCreate(BaseModel):
    ticket_id: int
    staff_id: int | None = None
    action_type: str = Field(min_length=1, max_length=32)
    description: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    labor_cost: Decimal | None = None
    parts_cost: Decimal | None = None
    total_cost: Decimal | None = None
    result: str | None = Field(default=None, max_length=16)
    evidence_paths: list[Any] | None = None
    parts: list[ActionPartCreate] = Field(default_factory=list)


# ---------------- 客户反馈 / 确认 ----------------


class RequestConfirmation(BaseModel):
    lock_version: int
    reason: str | None = Field(default=None, max_length=255)


class FeedbackCreate(BaseModel):
    ticket_id: int
    customer_id: int
    rating: int = Field(ge=1, le=5)
    resolved: bool | None = None
    comment: str | None = None
    feedback_source: str | None = Field(default=None, max_length=16)
    submitted_at: datetime | None = None


# ---------------- 报障入库 ----------------


class ServiceRequestCreate(BaseModel):
    customer_id: int | None = None
    product_id: int | None = None
    contract_id: int | None = None
    channel: str = Field(min_length=1, max_length=16)
    contact_name: str | None = Field(default=None, max_length=64)
    contact_phone: str | None = Field(default=None, max_length=32)
    symptom: str = Field(min_length=1)
    category: str | None = Field(default=None, max_length=16)
    priority: str | None = Field(default=None, max_length=16)
    is_major_fault: bool = False
    idempotency_key: str | None = Field(default=None, max_length=64)


# ---------------- 报障分类 ----------------


class RequestClassify(BaseModel):
    """服务请求分类入参（工具 3：classify_service_request）。"""

    lock_version: int
    category: str = Field(min_length=1, max_length=16)
    priority: str = Field(min_length=1, max_length=16)


# ---------------- 工单消息 ----------------


class TicketMessageCreate(BaseModel):
    ticket_id: int
    sender_type: str = Field(min_length=1, max_length=16)
    sender_id: int | None = None
    content: str = Field(min_length=1)
    message_type: str | None = Field(default=None, max_length=16)
    attachment_path: str | None = Field(default=None, max_length=255)
    is_internal: bool = False
