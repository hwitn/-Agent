"""工单消息 Service（Dev_B 域）。

工单沟通消息（客户 / 客服 / 工程师 / 系统），内部消息 ``is_internal=True`` 不对客户
可见。消息为业务表（AuditMixin），支持软删除。

写操作四件套：幂等（无天然幂等键）、超时先查状态、审计、权限在 API 层。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.exceptions import AppError, ErrorCode
from app.models.enums import MessageSenderType, MessageType
from app.repositories.tickets import TicketMessageRepository, TicketRepository
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import create_kwargs, enum_values

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.service_tickets import TicketMessage
    from app.schemas.auth import Principal
    from app.schemas.tickets import TicketMessageCreate


class TicketMessageService(BaseService["TicketMessage"]):
    """工单消息服务。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = TicketMessageRepository(session)
        self._tickets = TicketRepository(session)
        self._audit = AuditService(session)

    async def list_by_ticket(self, ticket_id: int) -> builtins.list[TicketMessage]:
        await self._tickets.get_or_404(ticket_id)
        return await self._repo.list_by_ticket_id(ticket_id)

    async def create(self, payload: TicketMessageCreate) -> TicketMessage:
        await self._tickets.get_or_404(payload.ticket_id)
        if payload.sender_type not in enum_values(MessageSenderType):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法发送者类型: {payload.sender_type}")
        if payload.message_type is not None and payload.message_type not in enum_values(
            MessageType
        ):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法消息类型: {payload.message_type}")
        message = await self._repo.create(**create_kwargs(payload, self._operator))
        await self._audit.record(
            "ticket_message", message.id, "create", self._operator, after=message
        )
        return message
