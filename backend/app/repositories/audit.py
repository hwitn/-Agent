"""审计日志 / Agent 工具事件 Repository（Dev_A 横切追加表，仅 create / list / get）。

``audit_log`` 与 ``agent_tool_events`` 归 Dev_A 建表并提供写入服务（阶段 3 七.4）；
Dev_B 调用 ``AuditService.record()``，不自行写表。Repository 仅暴露追加与查询。
"""

from __future__ import annotations

from sqlalchemy import select

from app.models.agent_tool_events import AgentToolEvent
from app.models.audit_log import AuditLog
from app.repositories.base import AppendOnlyRepository


class AuditLogRepository(AppendOnlyRepository[AuditLog]):
    model = AuditLog

    async def list_by_entity(self, entity_type: str, entity_id: int) -> list[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.entity_type == entity_type)
            .where(AuditLog.entity_id == entity_id)
            .order_by(AuditLog.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_by_trace_id(self, trace_id: str) -> list[AuditLog]:
        stmt = (
            select(AuditLog)
            .where(AuditLog.trace_id == trace_id)
            .order_by(AuditLog.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())


class AgentToolEventRepository(AppendOnlyRepository[AgentToolEvent]):
    model = AgentToolEvent

    async def list_by_ticket_id(self, ticket_id: int) -> list[AgentToolEvent]:
        stmt = (
            select(AgentToolEvent)
            .where(AgentToolEvent.ticket_id == ticket_id)
            .order_by(AgentToolEvent.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_by_trace_id(self, trace_id: str) -> list[AgentToolEvent]:
        stmt = (
            select(AgentToolEvent)
            .where(AgentToolEvent.trace_id == trace_id)
            .order_by(AgentToolEvent.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
