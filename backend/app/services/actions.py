"""服务动作与配件明细 Service（Dev_B 域，设计文档 11.15 / 11.16）。

一条工单可有多条服务动作；每条动作可挂多条配件明细（``subtotal = quantity ×
unit_price``，冗余便于统计）。动作主表与配件明细表均为业务表（AuditMixin），
支持乐观锁更新与软删除。

写操作四件套：幂等（无天然幂等键，由 API 层按需传 idempotency；本层不重复写相同
明细）、超时先查状态、审计（动作写一行）、权限在 API 层。
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from app.core.exceptions import AppError, ErrorCode
from app.models.enums import ActionResult, ActionType
from app.repositories.actions import ServiceActionPartRepository, ServiceActionRepository
from app.repositories.master import StaffRepository
from app.repositories.tickets import TicketRepository
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import create_kwargs, enum_values

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.service_actions import ServiceAction, ServiceActionPart
    from app.schemas.auth import Principal
    from app.schemas.tickets import ActionPartCreate, ServiceActionCreate


class ServiceActionService(BaseService["ServiceAction"]):
    """服务动作记录服务：含配件明细级联写入。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = ServiceActionRepository(session)
        self._parts = ServiceActionPartRepository(session)
        self._tickets = TicketRepository(session)
        self._staff = StaffRepository(session)
        self._audit = AuditService(session)

    # ---------------- 读 ----------------

    async def get(self, action_id: int) -> ServiceAction:
        return await self._repo.get_or_404(action_id)

    async def list_parts(self, action_id: int) -> builtins.list[ServiceActionPart]:
        await self._repo.get_or_404(action_id)
        return await self._parts.list_by_action_id(action_id)

    async def list_by_ticket(self, ticket_id: int) -> builtins.list[ServiceAction]:
        await self._tickets.get_or_404(ticket_id)
        return await self._repo.list_by_ticket_id(ticket_id)

    # ---------------- 写 ----------------

    async def create(self, payload: ServiceActionCreate) -> ServiceAction:
        await self._tickets.get_or_404(payload.ticket_id)
        if payload.staff_id is not None:
            await self._staff.get_or_404(payload.staff_id)
        self._validate_payload(payload)

        parts_cost = self._sum_parts(payload.parts)
        if payload.parts_cost is not None:
            parts_cost = payload.parts_cost
        total_cost = payload.total_cost
        if total_cost is None and payload.labor_cost is not None and parts_cost is not None:
            total_cost = payload.labor_cost + parts_cost

        kwargs = create_kwargs(payload, self._operator, exclude={"parts"})
        kwargs["parts_cost"] = parts_cost
        kwargs["total_cost"] = total_cost
        action = await self._repo.create(**kwargs)

        for part in payload.parts:
            subtotal = Decimal(part.quantity) * part.unit_price
            part_kwargs = create_kwargs(part, self._operator)
            part_kwargs["service_action_id"] = action.id
            part_kwargs["subtotal"] = subtotal
            await self._parts.create(**part_kwargs)

        await self._audit.record(
            "service_action", action.id, "create", self._operator, after=action
        )
        return action

    async def delete(self, action_id: int, lock_version: int) -> None:
        before, _ = await self._repo.get_by_id_optimistic(action_id)
        await self._repo.soft_delete(action_id, lock_version)
        await self._audit.record(
            "service_action", action_id, "delete", self._operator, before=before
        )

    @staticmethod
    def _validate_payload(payload: ServiceActionCreate) -> None:
        if payload.action_type not in enum_values(ActionType):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法服务动作类型: {payload.action_type}")
        if payload.result is not None and payload.result not in enum_values(ActionResult):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法动作结果: {payload.result}")

    @staticmethod
    def _sum_parts(parts: builtins.list[ActionPartCreate]) -> Decimal | None:
        if not parts:
            return None
        total = Decimal("0")
        for part in parts:
            total += Decimal(part.quantity) * part.unit_price
        return total
