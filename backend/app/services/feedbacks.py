"""客户反馈 / 满意度回访 Service（Dev_B 域，设计文档 11.18）。

``resolved=False`` 时触发工单重开流程（需求 P04-T05）：仅当工单处于 ``CLOSED``
态才调用 ``TicketService.reopen``，避免对在途工单误操作。重开逻辑（含状态历史与
审计）复用 ``TicketService``，不重复实现。

写操作四件套：幂等（无天然幂等键，同 ticket+customer 允许多次回访）、超时先查状态、
审计、权限在 API 层。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.exceptions import AppError, ErrorCode
from app.models.enums import FeedbackSource, TicketStatus
from app.repositories.customers import CustomerRepository
from app.repositories.feedbacks import CustomerFeedbackRepository
from app.repositories.tickets import TicketRepository
from app.schemas.tickets import TicketReopen
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import create_kwargs, enum_values

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.feedbacks import CustomerFeedback
    from app.schemas.auth import Principal
    from app.schemas.tickets import FeedbackCreate
    from app.services.tickets import TicketService


class FeedbackService(BaseService["CustomerFeedback"]):
    """客户反馈服务：记录回访，未解决则重开工单。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = CustomerFeedbackRepository(session)
        self._tickets = TicketRepository(session)
        self._customers = CustomerRepository(session)
        self._audit = AuditService(session)

    # ---------------- 读 ----------------

    async def get(self, feedback_id: int) -> CustomerFeedback:
        return await self._repo.get_or_404(feedback_id)

    async def list_by_ticket(self, ticket_id: int) -> builtins.list[CustomerFeedback]:
        await self._tickets.get_or_404(ticket_id)
        return await self._repo.list_by_ticket_id(ticket_id)

    # ---------------- 写 ----------------

    async def create(self, payload: FeedbackCreate) -> CustomerFeedback:
        ticket, version = await self._tickets.get_by_id_optimistic(payload.ticket_id)
        await self._customers.get_or_404(payload.customer_id)
        if payload.feedback_source is not None and payload.feedback_source not in enum_values(
            FeedbackSource
        ):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法反馈来源: {payload.feedback_source}")
        feedback = await self._repo.create(**create_kwargs(payload, self._operator))
        await self._audit.record(
            "customer_feedback", feedback.id, "create", self._operator, after=feedback
        )

        if payload.resolved is False and ticket.ticket_status == TicketStatus.CLOSED.value:
            reopen_payload: TicketReopen = TicketReopen(
                lock_version=version,
                reopen_reason=payload.comment or "客户反馈未解决，工单重开",
            )
            await self._ticket_service().reopen(payload.ticket_id, reopen_payload)
        return feedback

    def _ticket_service(self) -> TicketService:
        from app.services.tickets import TicketService

        return TicketService(self._session, self._principal)
