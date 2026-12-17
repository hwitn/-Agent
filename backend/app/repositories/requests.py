"""服务请求 / 报障原始记录 Repository（Dev_B 域）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.service_requests import ServiceRequest
from app.repositories.base import BaseRepository


class ServiceRequestRepository(BaseRepository[ServiceRequest]):
    model = ServiceRequest

    async def get_by_request_no(self, request_no: str) -> ServiceRequest | None:
        stmt = (
            select(ServiceRequest)
            .where(ServiceRequest.request_no == request_no)
            .where(ServiceRequest.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def get_by_idempotency_key(self, idempotency_key: str) -> ServiceRequest | None:
        """按幂等键查服务请求，供报障入库幂等返回；空键不命中。"""
        stmt = (
            select(ServiceRequest)
            .where(ServiceRequest.idempotency_key == idempotency_key)
            .where(ServiceRequest.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def list_by_customer_id(self, customer_id: int) -> list[ServiceRequest]:
        stmt = (
            select(ServiceRequest)
            .where(ServiceRequest.customer_id == customer_id)
            .where(ServiceRequest.is_deleted.is_(False))
            .order_by(ServiceRequest.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
