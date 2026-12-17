"""客户反馈 / 满意度回访 Repository（Dev_B 域）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.feedbacks import CustomerFeedback
from app.repositories.base import BaseRepository


class CustomerFeedbackRepository(BaseRepository[CustomerFeedback]):
    model = CustomerFeedback

    async def list_by_ticket_id(self, ticket_id: int) -> list[CustomerFeedback]:
        stmt = (
            select(CustomerFeedback)
            .where(CustomerFeedback.ticket_id == ticket_id)
            .where(CustomerFeedback.is_deleted.is_(False))
            .order_by(CustomerFeedback.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
