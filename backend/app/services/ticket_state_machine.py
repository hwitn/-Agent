"""工单域状态机集中定义（见《数据库设计文档》7.1~7.4）。

所有状态变更必须经本模块断言合法流转，非法转换抛
``AppError(STATE_TRANSITION_INVALID)``。规则函数均为纯函数，无副作用，
便于单测覆盖合法/非法全组合。

合法转换：

- 工单（7.1）：``OPEN → TRIAGED → ASSIGNED → IN_PROGRESS →
  PENDING_CONFIRMATION → CLOSED``，旁路 ``REOPENED``（回到 IN_PROGRESS）、
  ``ESCALATED``、``CANCELLED``；
- 派单（7.3）：``PENDING → ACCEPTED → COMPLETED`` / ``REJECTED`` /
  ``TRANSFERRED``；
- 升级（7.4）：``REQUESTED → APPROVED → EXECUTED`` / ``REJECTED``，
  超时未审批不默认批准（由调用方控制，不在此自动流转）；
- 合同（7.2）：``DRAFT → ACTIVE → EXPIRED / TERMINATED``。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.core.exceptions import AppError, ErrorCode
from app.core.security import as_utc_aware, utcnow
from app.models.enums import (
    AssignmentStatus,
    ContractStatus,
    EscalationStatus,
    TicketStatus,
)

TICKET_TRANSITIONS: dict[str, frozenset[str]] = {
    TicketStatus.OPEN.value: frozenset(
        {
            TicketStatus.TRIAGED.value,
            TicketStatus.ESCALATED.value,
            TicketStatus.CANCELLED.value,
        }
    ),
    TicketStatus.TRIAGED.value: frozenset(
        {
            TicketStatus.ASSIGNED.value,
            TicketStatus.ESCALATED.value,
            TicketStatus.CANCELLED.value,
        }
    ),
    TicketStatus.ASSIGNED.value: frozenset(
        {
            TicketStatus.IN_PROGRESS.value,
            TicketStatus.ESCALATED.value,
            TicketStatus.CANCELLED.value,
        }
    ),
    TicketStatus.IN_PROGRESS.value: frozenset(
        {
            TicketStatus.PENDING_CONFIRMATION.value,
            TicketStatus.ESCALATED.value,
            TicketStatus.CANCELLED.value,
        }
    ),
    TicketStatus.PENDING_CONFIRMATION.value: frozenset(
        {
            TicketStatus.CLOSED.value,
            TicketStatus.IN_PROGRESS.value,
            TicketStatus.ESCALATED.value,
            TicketStatus.CANCELLED.value,
        }
    ),
    TicketStatus.CLOSED.value: frozenset({TicketStatus.REOPENED.value}),
    TicketStatus.REOPENED.value: frozenset({TicketStatus.IN_PROGRESS.value}),
    TicketStatus.ESCALATED.value: frozenset(
        {
            TicketStatus.IN_PROGRESS.value,
            TicketStatus.CLOSED.value,
            TicketStatus.CANCELLED.value,
        }
    ),
    TicketStatus.CANCELLED.value: frozenset(),
}

TICKET_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {TicketStatus.CLOSED.value, TicketStatus.CANCELLED.value}
)

ASSIGNMENT_TRANSITIONS: dict[str, frozenset[str]] = {
    AssignmentStatus.PENDING.value: frozenset(
        {AssignmentStatus.ACCEPTED.value, AssignmentStatus.REJECTED.value}
    ),
    AssignmentStatus.ACCEPTED.value: frozenset(
        {AssignmentStatus.COMPLETED.value, AssignmentStatus.TRANSFERRED.value}
    ),
    AssignmentStatus.REJECTED.value: frozenset(),
    AssignmentStatus.TRANSFERRED.value: frozenset(),
    AssignmentStatus.COMPLETED.value: frozenset(),
}

ESCALATION_TRANSITIONS: dict[str, frozenset[str]] = {
    EscalationStatus.REQUESTED.value: frozenset(
        {EscalationStatus.APPROVED.value, EscalationStatus.REJECTED.value}
    ),
    EscalationStatus.APPROVED.value: frozenset({EscalationStatus.EXECUTED.value}),
    EscalationStatus.REJECTED.value: frozenset(),
    EscalationStatus.EXECUTED.value: frozenset(),
}

CONTRACT_TRANSITIONS: dict[str, frozenset[str]] = {
    ContractStatus.DRAFT.value: frozenset({ContractStatus.ACTIVE.value}),
    ContractStatus.ACTIVE.value: frozenset(
        {ContractStatus.EXPIRED.value, ContractStatus.TERMINATED.value}
    ),
    ContractStatus.EXPIRED.value: frozenset(),
    ContractStatus.TERMINATED.value: frozenset(),
}


def _assert_transition(
    name: str, table: dict[str, frozenset[str]], from_status: str, to_status: str
) -> None:
    allowed = table.get(from_status)
    if allowed is None:
        raise AppError(ErrorCode.STATE_TRANSITION_INVALID, f"未知的{name}状态: {from_status}")
    if to_status not in allowed:
        raise AppError(
            ErrorCode.STATE_TRANSITION_INVALID,
            f"{name}状态非法转换: {from_status} → {to_status}",
        )


def assert_ticket_transition(from_status: str, to_status: str) -> None:
    """断言工单状态 ``from_status → to_status`` 合法，否则抛 ``STATE_TRANSITION_INVALID``。"""
    _assert_transition("工单", TICKET_TRANSITIONS, from_status, to_status)


def assert_assignment_transition(from_status: str, to_status: str) -> None:
    """断言派单状态合法转换。"""
    _assert_transition("派单", ASSIGNMENT_TRANSITIONS, from_status, to_status)


def assert_escalation_transition(from_status: str, to_status: str) -> None:
    """断言升级状态合法转换。"""
    _assert_transition("升级", ESCALATION_TRANSITIONS, from_status, to_status)


def assert_contract_transition(from_status: str, to_status: str) -> None:
    """断言合同状态合法转换。"""
    _assert_transition("合同", CONTRACT_TRANSITIONS, from_status, to_status)


def is_ticket_terminal(status: str) -> bool:
    """工单是否终态（CLOSED / CANCELLED），终态不可再流转。"""
    return status in TICKET_TERMINAL_STATUSES


def compute_sla_deadline(started_at: datetime, minutes: int) -> datetime:
    """SLA 时限：起始时间 + 分钟数（起始与返回均为 UTC 感知时间）。"""
    return started_at + timedelta(minutes=minutes)


def is_sla_breached(due_at: datetime | None, now: datetime | None = None) -> bool:
    """是否已超 SLA 时限；``due_at`` 为空视为不考核（不违约）。

    ``due_at`` 可能来自无时区数据库列（naive），比较前统一归一为 UTC 感知时间。
    """
    if due_at is None:
        return False
    current = as_utc_aware(now) if now is not None else utcnow()
    return current > as_utc_aware(due_at)
