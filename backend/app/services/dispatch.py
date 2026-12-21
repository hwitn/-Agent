"""派单推荐 Service（Dev_A 域，工具 12：recommend_assignee）。

基于员工技能 / 产品覆盖 / 区域过滤在线工程师，按当前在途工单负载升序推荐。
负载数据跨域只读调用 Dev_B 的 ``AssignmentRepository.count_open_tickets``，
不直连对方 Model（见 Dev_A.md / Dev_B.md 4.2 跨域只读契约）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.models.enums import StaffStatus
from app.models.master import Staff
from app.repositories.assignments import AssignmentRepository
from app.repositories.master import StaffRepository
from app.repositories.tickets import TicketRepository
from app.services.audit import snapshot
from app.services.base import BaseService

if TYPE_CHECKING:
    import builtins

    from app.schemas.auth import Principal


def _list_contains(values: Any, target: Any) -> bool:
    return isinstance(values, list) and target in values


class DispatchRecommendationService(BaseService["Staff"]):
    """处理人推荐服务（只读，不写库）。"""

    def __init__(self, session: Any, principal: Principal) -> None:
        super().__init__(session, principal)
        self._staff = StaffRepository(session)
        self._assignments = AssignmentRepository(session)
        self._tickets = TicketRepository(session)

    async def recommend(
        self,
        *,
        category: str | None = None,
        product_id: int | None = None,
        region: str | None = None,
        limit: int = 5,
    ) -> builtins.list[dict[str, Any]]:
        """推荐在线且匹配技能/产品/区域的处理人，按在途工单负载升序返回前 N 名。"""
        filters: list[Any] = [
            Staff.staff_status == StaffStatus.ONLINE.value,
            Staff.is_deleted.is_(False),
        ]
        if region:
            filters.append(Staff.region == region)
        result = await self._staff.list(page=1, page_size=500, filters=filters)
        candidates: list[dict[str, Any]] = []
        for staff in result.items:
            if category is not None and not _list_contains(staff.skills, category):
                continue
            if product_id is not None and not _list_contains(staff.product_ids, product_id):
                continue
            load = await self._assignments.count_open_tickets(staff.id)
            candidates.append({"staff": snapshot(staff), "load": load})
        candidates.sort(key=lambda item: item["load"])
        return candidates[:limit]

    async def recommend_for_ticket(
        self,
        ticket_id: int,
        *,
        category: str | None = None,
        product_id: int | None = None,
        region: str | None = None,
        limit: int = 5,
    ) -> builtins.list[dict[str, Any]]:
        """基于工单推荐处理人：缺省的 category / product 从工单回填，可被显式参数覆盖。"""
        if category is None or product_id is None:
            ticket = await self._tickets.get(ticket_id)
            if ticket is not None:
                category = category or ticket.category
                if product_id is None:
                    product_id = ticket.product_id
        return await self.recommend(
            category=category, product_id=product_id, region=region, limit=limit
        )
