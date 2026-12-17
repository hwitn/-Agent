"""工单升级记录 Repository（Dev_B 域）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.escalations import TicketEscalation
from app.repositories.base import BaseRepository


class TicketEscalationRepository(BaseRepository[TicketEscalation]):
    model = TicketEscalation

    async def list_by_ticket_id(self, ticket_id: int) -> list[TicketEscalation]:
        stmt = (
            select(TicketEscalation)
            .where(TicketEscalation.ticket_id == ticket_id)
            .where(TicketEscalation.is_deleted.is_(False))
            .order_by(TicketEscalation.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
