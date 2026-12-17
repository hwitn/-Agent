"""服务动作与配件明细 Repository（Dev_B 域）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.service_actions import ServiceAction, ServiceActionPart
from app.repositories.base import BaseRepository


class ServiceActionRepository(BaseRepository[ServiceAction]):
    model = ServiceAction

    async def list_by_ticket_id(self, ticket_id: int) -> list[ServiceAction]:
        stmt = (
            select(ServiceAction)
            .where(ServiceAction.ticket_id == ticket_id)
            .where(ServiceAction.is_deleted.is_(False))
            .order_by(ServiceAction.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())


class ServiceActionPartRepository(BaseRepository[ServiceActionPart]):
    model = ServiceActionPart

    async def list_by_action_id(self, service_action_id: int) -> list[ServiceActionPart]:
        stmt = (
            select(ServiceActionPart)
            .where(ServiceActionPart.service_action_id == service_action_id)
            .where(ServiceActionPart.is_deleted.is_(False))
            .order_by(ServiceActionPart.id.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
