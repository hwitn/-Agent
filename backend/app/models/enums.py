"""业务枚举集中定义（见《数据库设计文档》第六节）。

数据库统一存 ``VARCHAR``，代码层用 ``str`` Enum 获得强类型与 IDE 补全。
新增枚举值须经评审并补迁移（DB 端无 CHECK 约束，约束在 Service 规则层）。
整数型枚举（如满意度 1–5）使用 ``IntEnum``。
"""

from __future__ import annotations

from enum import IntEnum, StrEnum


class TicketStatus(StrEnum):
    """工单状态机（见设计文档 7.1）。"""

    OPEN = "OPEN"
    TRIAGED = "TRIAGED"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    CLOSED = "CLOSED"
    REOPENED = "REOPENED"
    ESCALATED = "ESCALATED"
    CANCELLED = "CANCELLED"


class TicketPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TicketCategory(StrEnum):
    INSTALL = "INSTALL"
    FAULT = "FAULT"
    CONSULT = "CONSULT"
    MAINTENANCE = "MAINTENANCE"
    TRAINING = "TRAINING"
    OTHER = "OTHER"


class ContractStatus(StrEnum):
    """合同状态机（见设计文档 7.2）。"""

    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    TERMINATED = "TERMINATED"


class ContractLevel(StrEnum):
    BASIC = "BASIC"
    STANDARD = "STANDARD"
    PREMIUM = "PREMIUM"
    ELITE = "ELITE"


class AssignmentStatus(StrEnum):
    """派单状态（见设计文档 7.3）。"""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    TRANSFERRED = "TRANSFERRED"
    COMPLETED = "COMPLETED"


class EscalationStatus(StrEnum):
    """升级状态（见设计文档 7.4）。"""

    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTED = "EXECUTED"


class FeedbackRating(IntEnum):
    """客户满意度 1–5。"""

    ONE = 1
    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5


class KnowledgeType(StrEnum):
    MANUAL = "MANUAL"
    FAQ = "FAQ"
    CASE = "CASE"
    POLICY = "POLICY"
    SOP = "SOP"
    SLA_RULE = "SLA_RULE"


class KnowledgeStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class MessageSenderType(StrEnum):
    CUSTOMER = "CUSTOMER"
    AGENT = "AGENT"
    STAFF = "STAFF"
    SYSTEM = "SYSTEM"


class StaffStatus(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    BUSY = "BUSY"
    LEAVE = "LEAVE"


class ProductStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISCONTINUED = "DISCONTINUED"


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


# ---- 以下枚举散落于逐表字段字典，集中于此以便强类型引用 ----


class CustomerType(StrEnum):
    ENTERPRISE = "ENTERPRISE"
    INDIVIDUAL = "INDIVIDUAL"


class RequestChannel(StrEnum):
    WEB = "WEB"
    PHONE = "PHONE"
    API = "API"
    AGENT = "AGENT"


class RequestStatus(StrEnum):
    NEW = "NEW"
    TRIAGED = "TRIAGED"
    SELF_SOLVED = "SELF_SOLVED"
    TICKET_CREATED = "TICKET_CREATED"
    TRANSFERRED_HUMAN = "TRANSFERRED_HUMAN"


class TicketSource(StrEnum):
    AGENT = "AGENT"
    MANUAL = "MANUAL"
    API = "API"


class ConfirmationStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"


class MessageType(StrEnum):
    TEXT = "TEXT"
    IMAGE = "IMAGE"
    FILE = "FILE"
    SYSTEM = "SYSTEM"


class ActionType(StrEnum):
    DIAGNOSE = "DIAGNOSE"
    REPAIR = "REPAIR"
    REPLACE = "REPLACE"
    ONSITE = "ONSITE"
    CONSULT = "CONSULT"
    OTHER = "OTHER"


class ActionResult(StrEnum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    DEFERRED = "DEFERRED"


class EscalationType(StrEnum):
    AUTO = "AUTO"
    MANUAL = "MANUAL"


class FeedbackSource(StrEnum):
    CONFIRMATION = "CONFIRMATION"
    REVIEW = "REVIEW"


class AuditAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    STATE_CHANGE = "STATE_CHANGE"
    APPROVE = "APPROVE"
    REJECT = "REJECT"


class RuleCheckResult(StrEnum):
    PASSED = "PASSED"
    REJECTED = "REJECTED"
    SKIPPED = "SKIPPED"


class ExecutionStatus(StrEnum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    REJECTED = "REJECTED"


class InternalEntityType(StrEnum):
    """external_id_mappings.internal_type 取值。"""

    CUSTOMER = "customer"
    CONTRACT = "contract"
    PRODUCT = "product"
    STAFF = "staff"
