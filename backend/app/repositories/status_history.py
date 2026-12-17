"""工单状态变更历史 Repository（Dev_B 追加表，仅 create / list / get）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.status_history import TicketStatusHistory
from app.repositories.base import AppendOnlyRepository


class TicketStatusHistoryRepository(AppendOnlyRepository[TicketStatusHistory]):
    model = TicketStatusHistory

    async def list_by_ticket_id(self, ticket_id: int) -> list[TicketStatusHistory]:
        stmt = (
            select(TicketStatusHistory)
            .where(TicketStatusHistory.ticket_id == ticket_id)
            .order_by(TicketStatusHistory.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
