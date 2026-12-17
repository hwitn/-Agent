"""工单核心 Repository（Dev_B 域）。

跨域只读暴露（供 Dev_A 调用，见 Dev_A.md / Dev_B.md 4.2）：
- ``TicketRepository.get_ticket_created_at``：SLA 时限计算用工单创建时间；
- ``TicketRepository.get_status``：工单状态只读查询。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from app.models.service_tickets import ServiceTicket, TicketMessage
from app.repositories.base import BaseRepository

if TYPE_CHECKING:
    from datetime import datetime


class TicketRepository(BaseRepository[ServiceTicket]):
    model = ServiceTicket

    async def get_by_ticket_no(self, ticket_no: str) -> ServiceTicket | None:
        stmt = (
            select(ServiceTicket)
            .where(ServiceTicket.ticket_no == ticket_no)
            .where(ServiceTicket.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def get_by_idempotency_key(self, idempotency_key: str) -> ServiceTicket | None:
        """按幂等键查工单，供 create 幂等返回；空键不命中。"""
        stmt = (
            select(ServiceTicket)
            .where(ServiceTicket.idempotency_key == idempotency_key)
            .where(ServiceTicket.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def get_status(self, ticket_id: int) -> str | None:
        ticket = await self.get(ticket_id)
        return ticket.ticket_status if ticket is not None else None

    async def get_ticket_created_at(self, ticket_id: int) -> datetime | None:
        ticket = await self.get(ticket_id)
        return ticket.created_at if ticket is not None else None


class TicketMessageRepository(BaseRepository[TicketMessage]):
    model = TicketMessage

    async def list_by_ticket_id(self, ticket_id: int) -> list[TicketMessage]:
        stmt = (
            select(TicketMessage)
            .where(TicketMessage.ticket_id == ticket_id)
            .where(TicketMessage.is_deleted.is_(False))
            .order_by(TicketMessage.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
