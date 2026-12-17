"""工单派单 Service（追加表，Dev_B 域）。

``ticket_assignments`` 为追加式历史表：每次派单 / 转派新增一行，当前有效派单
以 ``is_current=1`` 标识。正常仅 create / list / get，仅两处受控例外：
``clear_current`` 切换 current 指针、``update_status`` 按期望状态条件更新当前行
（见 Repository 与设计文档 11.14）。

派单状态机（7.3）：``PENDING → ACCEPTED → COMPLETED`` / ``REJECTED`` /
``TRANSFERRED``，所有流转经 ``ticket_state_machine.assert_assignment_transition``
集中校验，非法转换抛 ``STATE_TRANSITION_INVALID``。

写操作四件套：幂等（当前有效派单已指向同一处理人且活跃则直接返回；状态已达目标态
直接返回）、超时先查状态（每次写前重读当前行）、审计（每写一行）、权限在 API 层。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.security import utcnow
from app.models.enums import AssignmentStatus, TicketStatus
from app.repositories.assignments import AssignmentRepository
from app.repositories.master import StaffRepository
from app.repositories.tickets import TicketRepository
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import record_status_history
from app.services.ticket_state_machine import assert_assignment_transition

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.assignments import TicketAssignment
    from app.schemas.auth import Principal
    from app.schemas.tickets import AssignmentCreate, AssignmentReject, AssignmentTransfer

_ACTIVE_STATUSES = frozenset({AssignmentStatus.PENDING.value, AssignmentStatus.ACCEPTED.value})


class AssignmentService(BaseService["TicketAssignment"]):
    """派单记录生命周期服务：派单 / 接单 / 拒单 / 转派 / 完成。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = AssignmentRepository(session)
        self._tickets = TicketRepository(session)
        self._staff = StaffRepository(session)
        self._audit = AuditService(session)

    # ---------------- 读 ----------------

    async def get_current(self, ticket_id: int) -> TicketAssignment | None:
        await self._tickets.get_or_404(ticket_id)
        return await self._repo.get_current(ticket_id)

    async def list_by_ticket(self, ticket_id: int) -> builtins.list[TicketAssignment]:
        await self._tickets.get_or_404(ticket_id)
        return await self._repo.list_by_ticket_id(ticket_id)

    async def get_staff_load(self, staff_id: int) -> int:
        return await self._repo.get_active_load(staff_id)

    # ---------------- 写 ----------------

    async def create(self, payload: AssignmentCreate) -> TicketAssignment:
        """直接创建派单记录（系统 / 自动派单路径），并保持工单状态同步。"""
        ticket, version = await self._tickets.get_by_id_optimistic(payload.ticket_id)
        await self._staff.get_or_404(payload.to_staff_id)
        current = await self._repo.get_current(payload.ticket_id)
        if (
            current is not None
            and current.to_staff_id == payload.to_staff_id
            and current.assignment_status in _ACTIVE_STATUSES
        ):
            return current
        await self._repo.clear_current(payload.ticket_id)
        assignment = await self._repo.create(
            ticket_id=payload.ticket_id,
            from_staff_id=payload.from_staff_id,
            to_staff_id=payload.to_staff_id,
            assigned_by=self._operator,
            assignment_status=AssignmentStatus.PENDING.value,
            reason=payload.reason,
            is_current=True,
            created_by=self._operator,
        )
        if ticket.ticket_status == TicketStatus.TRIAGED.value:
            updated = await self._tickets.update(
                payload.ticket_id,
                {
                    "ticket_status": TicketStatus.ASSIGNED.value,
                    "assigned_staff_id": payload.to_staff_id,
                    "updated_by": self._operator,
                },
                version,
            )
            await record_status_history(
                self._session,
                payload.ticket_id,
                ticket.ticket_status,
                TicketStatus.ASSIGNED.value,
                operator=self._operator,
                reason=payload.reason or "派单",
            )
            await self._audit.record(
                "ticket", payload.ticket_id, "assign", self._operator, before=ticket, after=updated
            )
        await self._audit.record(
            "assignment", assignment.id, "create", self._operator, after=assignment
        )
        return assignment

    async def accept(self, assignment_id: int) -> TicketAssignment:
        assignment = await self._repo.get_or_404(assignment_id)
        if assignment.assignment_status == AssignmentStatus.ACCEPTED.value:
            return assignment
        assert_assignment_transition(assignment.assignment_status, AssignmentStatus.ACCEPTED.value)
        updated = await self._repo.update_status(
            assignment_id,
            AssignmentStatus.PENDING.value,
            assignment_status=AssignmentStatus.ACCEPTED.value,
            accepted_at=utcnow(),
        )
        await self._audit.record(
            "assignment", assignment_id, "accept", self._operator, before=assignment, after=updated
        )
        return updated

    async def reject(self, assignment_id: int, payload: AssignmentReject) -> TicketAssignment:
        assignment = await self._repo.get_or_404(assignment_id)
        if assignment.assignment_status == AssignmentStatus.REJECTED.value:
            return assignment
        assert_assignment_transition(assignment.assignment_status, AssignmentStatus.REJECTED.value)
        updated = await self._repo.update_status(
            assignment_id,
            AssignmentStatus.PENDING.value,
            assignment_status=AssignmentStatus.REJECTED.value,
            rejected_at=utcnow(),
            reject_reason=payload.reject_reason,
        )
        await self._audit.record(
            "assignment", assignment_id, "reject", self._operator, before=assignment, after=updated
        )
        return updated

    async def transfer(self, assignment_id: int, payload: AssignmentTransfer) -> TicketAssignment:
        old = await self._repo.get_or_404(assignment_id)
        await self._staff.get_or_404(payload.to_staff_id)
        ticket, version = await self._tickets.get_by_id_optimistic(old.ticket_id)
        current = await self._repo.get_current(old.ticket_id)
        if (
            current is not None
            and current.id == assignment_id
            and current.to_staff_id == payload.to_staff_id
            and current.assignment_status in _ACTIVE_STATUSES
        ):
            return current
        assert_assignment_transition(old.assignment_status, AssignmentStatus.TRANSFERRED.value)
        await self._repo.update_status(
            assignment_id,
            AssignmentStatus.ACCEPTED.value,
            assignment_status=AssignmentStatus.TRANSFERRED.value,
        )
        await self._repo.clear_current(old.ticket_id)
        new_assignment = await self._repo.create(
            ticket_id=old.ticket_id,
            from_staff_id=old.to_staff_id,
            to_staff_id=payload.to_staff_id,
            assigned_by=self._operator,
            assignment_status=AssignmentStatus.PENDING.value,
            reason=payload.reason,
            is_current=True,
            created_by=self._operator,
        )
        if ticket.assigned_staff_id != payload.to_staff_id:
            updated_ticket = await self._tickets.update(
                old.ticket_id,
                {"assigned_staff_id": payload.to_staff_id, "updated_by": self._operator},
                version,
            )
            await self._audit.record(
                "ticket",
                old.ticket_id,
                "transfer",
                self._operator,
                before=ticket,
                after=updated_ticket,
            )
        await self._audit.record(
            "assignment", new_assignment.id, "transfer", self._operator, after=new_assignment
        )
        return new_assignment

    async def complete(self, assignment_id: int) -> TicketAssignment:
        assignment = await self._repo.get_or_404(assignment_id)
        if assignment.assignment_status == AssignmentStatus.COMPLETED.value:
            return assignment
        assert_assignment_transition(assignment.assignment_status, AssignmentStatus.COMPLETED.value)
        updated = await self._repo.update_status(
            assignment_id,
            AssignmentStatus.ACCEPTED.value,
            assignment_status=AssignmentStatus.COMPLETED.value,
        )
        await self._audit.record(
            "assignment",
            assignment_id,
            "complete",
            self._operator,
            before=assignment,
            after=updated,
        )
        return updated
