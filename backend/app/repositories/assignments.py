"""工单派单 Repository（追加表，正常仅 create / list / get）。

跨域只读暴露（供 Dev_A 调用，见 Dev_A.md / Dev_B.md 4.2）：
- ``count_open_tickets(staff_id)``：推荐处理人时计算员工在途工单负载；
- ``get_active_load(staff_id)``：同上语义的负载别名。

追加表受控例外（设计文档 11.14：状态流转新增记录而非更新，is_current 切换除外）：
- ``clear_current``：切换 current 指针，不删除历史行；
- ``update_status``：按期望状态条件更新当前行的状态/时间字段，历史行不变。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import func, select, update

from app.core.exceptions import ConcurrencyConflictError, NotFoundError
from app.models.assignments import TicketAssignment
from app.models.enums import AssignmentStatus
from app.repositories.base import AppendOnlyRepository

if TYPE_CHECKING:
    from sqlalchemy.engine import CursorResult

_ACTIVE_ASSIGNMENT_STATUSES = (AssignmentStatus.PENDING.value, AssignmentStatus.ACCEPTED.value)


class AssignmentRepository(AppendOnlyRepository[TicketAssignment]):
    model = TicketAssignment

    async def list_by_ticket_id(self, ticket_id: int) -> list[TicketAssignment]:
        stmt = (
            select(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket_id)
            .order_by(TicketAssignment.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_current(self, ticket_id: int) -> TicketAssignment | None:
        stmt = (
            select(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket_id)
            .where(TicketAssignment.is_current.is_(True))
        )
        return await self.session.scalar(stmt)

    async def count_open_tickets(self, staff_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(TicketAssignment)
            .where(TicketAssignment.to_staff_id == staff_id)
            .where(TicketAssignment.is_current.is_(True))
            .where(TicketAssignment.assignment_status.in_(_ACTIVE_ASSIGNMENT_STATUSES))
        )
        return int(await self.session.scalar(stmt) or 0)

    async def get_active_load(self, staff_id: int) -> int:
        """员工当前在途工单负载，与 ``count_open_tickets`` 等价。"""
        return await self.count_open_tickets(staff_id)

    async def clear_current(self, ticket_id: int) -> None:
        """将该工单所有 ``is_current=True`` 的派单置为 False（重新派单/转派前调用）。

        追加表受控例外：仅切换 current 指针，不删除任何历史行
        （设计文档 11.14：状态流转新增记录而非更新，is_current 切换除外）。
        """
        stmt = (
            update(TicketAssignment)
            .where(TicketAssignment.ticket_id == ticket_id)
            .where(TicketAssignment.is_current.is_(True))
            .values(is_current=False)
        )
        await self.session.execute(stmt)

    async def update_status(
        self, assignment_id: int, expected_status: str, **values: Any
    ) -> TicketAssignment:
        """按期望状态条件更新当前派单行（无 lock_version，以状态作并发守卫）。

        ``WHERE id = ? AND assignment_status = ?``；命中 0 行时区分不存在与
        并发冲突：存在则抛 ``ConcurrencyConflictError``，否则 ``NotFoundError``。
        追加表受控例外：仅更新当前行的状态/时间字段，历史行不变。
        """
        stmt = (
            update(TicketAssignment)
            .where(TicketAssignment.id == assignment_id)
            .where(TicketAssignment.assignment_status == expected_status)
            .values(**values)
        )
        result = cast("CursorResult[Any]", await self.session.execute(stmt))
        if result.rowcount == 0:
            existing = await self.get(assignment_id)
            if existing is None:
                raise NotFoundError(f"派单记录不存在: {assignment_id}")
            raise ConcurrencyConflictError()
        return await self.get_or_404(assignment_id)
