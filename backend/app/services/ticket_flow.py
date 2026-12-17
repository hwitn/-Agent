"""工单域共享辅助：kwargs 构造与状态流转落历史。

- ``create_kwargs`` / ``update_values``：与主数据域样板一致，过滤空值、注入
  审计字段；``exclude`` 用于剔除 schema 中存在但模型无对应列的嵌套字段（如
  服务动作的 ``parts`` 明细单独落子表）。
- ``transition_ticket_status``：工单状态变更的唯一入口——先经状态机断言合法，
  再乐观锁更新工单状态，最后追加一条 ``ticket_status_history``（仅 INSERT）。
  工单状态变更必须走此函数，禁止 Service 直接 UPDATE ``ticket_status``。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.core.logging import get_trace_id
from app.repositories.status_history import TicketStatusHistoryRepository
from app.repositories.tickets import TicketRepository
from app.services.ticket_state_machine import assert_ticket_transition

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.service_tickets import ServiceTicket
    from app.models.status_history import TicketStatusHistory


def enum_values(enum_cls: type[Any]) -> set[str]:
    return {e.value for e in enum_cls}


def create_kwargs(
    payload: Any, operator: str, *, exclude: set[str] | None = None
) -> dict[str, Any]:
    skip = exclude or set()
    kwargs = {k: v for k, v in payload.model_dump().items() if k not in skip and v is not None}
    kwargs["created_by"] = operator
    kwargs["updated_by"] = operator
    return kwargs


def update_values(
    payload: Any, operator: str, *, exclude: set[str] | None = None
) -> dict[str, Any]:
    skip = (exclude or set()) | {"lock_version"}
    values = {k: v for k, v in payload.model_dump().items() if k not in skip and v is not None}
    values["updated_by"] = operator
    return values


async def record_status_history(
    session: AsyncSession,
    ticket_id: int,
    from_status: str | None,
    to_status: str,
    *,
    operator: str,
    reason: str | None = None,
    related_escalation_id: int | None = None,
) -> TicketStatusHistory:
    """追加一条工单状态变更历史（仅 INSERT，禁止 UPDATE/DELETE）。"""
    return await TicketStatusHistoryRepository(session).create(
        ticket_id=ticket_id,
        from_status=from_status,
        to_status=to_status,
        changed_by=operator,
        change_reason=reason,
        related_escalation_id=related_escalation_id,
        trace_id=get_trace_id() or None,
        created_by=operator,
    )


async def transition_ticket_status(
    session: AsyncSession,
    ticket: ServiceTicket,
    to_status: str,
    *,
    reason: str | None,
    operator: str,
    expected_version: int,
    related_escalation_id: int | None = None,
) -> ServiceTicket:
    """断言合法转换 → 乐观锁更新工单状态 → 追加状态历史；返回更新后的工单。

    幂等约定由调用方负责：若 ``ticket.ticket_status == to_status`` 应直接返回
    原对象，不调用本函数（避免写入无意义历史）。分诊/派单需在同一 UPDATE 内
    合并其他字段时，由调用方自行更新后调 ``record_status_history``。
    """
    from_status = ticket.ticket_status
    assert_ticket_transition(from_status, to_status)
    updated = await TicketRepository(session).update(
        ticket.id,
        {"ticket_status": to_status, "updated_by": operator},
        expected_version,
    )
    await record_status_history(
        session,
        ticket.id,
        from_status,
        to_status,
        operator=operator,
        reason=reason,
        related_escalation_id=related_escalation_id,
    )
    return updated
