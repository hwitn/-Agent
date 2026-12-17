"""工单升级 Service（Dev_B 域）。

升级状态机（7.4）：``REQUESTED → APPROVED → EXECUTED`` / ``REJECTED``，超时未审批
不默认批准（需求 11.4）。所有流转经 ``ticket_state_machine.assert_escalation_transition``
集中校验。

升级申请创建时同步将工单置为 ``ESCALATED``（若尚未处于该态）；工单关闭前
``TicketService`` 会校验不存在未处理（REQUESTED / APPROVED）的升级申请。

写操作四件套：幂等（状态已达目标态直接返回）、超时先查状态、审计、权限在 API 层。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.exceptions import AppError, ErrorCode
from app.core.security import utcnow
from app.models.enums import EscalationStatus, EscalationType, TicketStatus
from app.repositories.escalations import TicketEscalationRepository
from app.repositories.tickets import TicketRepository
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import create_kwargs, enum_values, transition_ticket_status
from app.services.ticket_state_machine import assert_escalation_transition

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.escalations import TicketEscalation
    from app.schemas.auth import Principal
    from app.schemas.tickets import EscalationCreate, EscalationDecision

_UNRESOLVED = frozenset({EscalationStatus.REQUESTED.value, EscalationStatus.APPROVED.value})


class EscalationService(BaseService["TicketEscalation"]):
    """升级申请服务：申请 / 审批通过 / 驳回 / 执行。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = TicketEscalationRepository(session)
        self._tickets = TicketRepository(session)
        self._audit = AuditService(session)

    # ---------------- 读 ----------------

    async def get(self, escalation_id: int) -> TicketEscalation:
        return await self._repo.get_or_404(escalation_id)

    async def list_by_ticket(self, ticket_id: int) -> builtins.list[TicketEscalation]:
        await self._tickets.get_or_404(ticket_id)
        return await self._repo.list_by_ticket_id(ticket_id)

    # ---------------- 写 ----------------

    async def create(self, payload: EscalationCreate) -> TicketEscalation:
        ticket, version = await self._tickets.get_by_id_optimistic(payload.ticket_id)
        self._validate_payload(payload)
        for esc in await self._repo.list_by_ticket_id(payload.ticket_id):
            if esc.escalation_status in _UNRESOLVED:
                raise AppError(ErrorCode.BUSINESS_ERROR, "该工单存在未处理的升级申请")
        kwargs = create_kwargs(payload, self._operator)
        kwargs["escalation_status"] = EscalationStatus.REQUESTED.value
        kwargs["requested_by"] = self._operator
        escalation = await self._repo.create(**kwargs)
        if ticket.ticket_status != TicketStatus.ESCALATED.value:
            await transition_ticket_status(
                self._session,
                ticket,
                TicketStatus.ESCALATED.value,
                reason=payload.escalation_reason,
                operator=self._operator,
                expected_version=version,
                related_escalation_id=escalation.id,
            )
        await self._audit.record(
            "escalation", escalation.id, "create", self._operator, after=escalation
        )
        return escalation

    async def approve(self, escalation_id: int, payload: EscalationDecision) -> TicketEscalation:
        before, _ = await self._repo.get_by_id_optimistic(escalation_id)
        if before.escalation_status == EscalationStatus.APPROVED.value:
            return before
        assert_escalation_transition(before.escalation_status, EscalationStatus.APPROVED.value)
        updated = await self._repo.update(
            escalation_id,
            {
                "escalation_status": EscalationStatus.APPROVED.value,
                "approved_by": self._principal.id,
                "approved_at": utcnow(),
                "approval_comment": payload.approval_comment,
                "updated_by": self._operator,
            },
            payload.lock_version,
        )
        await self._audit.record(
            "escalation", escalation_id, "approve", self._operator, before=before, after=updated
        )
        return updated

    async def reject(self, escalation_id: int, payload: EscalationDecision) -> TicketEscalation:
        before, _ = await self._repo.get_by_id_optimistic(escalation_id)
        if before.escalation_status == EscalationStatus.REJECTED.value:
            return before
        assert_escalation_transition(before.escalation_status, EscalationStatus.REJECTED.value)
        updated = await self._repo.update(
            escalation_id,
            {
                "escalation_status": EscalationStatus.REJECTED.value,
                "approved_by": self._principal.id,
                "approved_at": utcnow(),
                "approval_comment": payload.approval_comment,
                "updated_by": self._operator,
            },
            payload.lock_version,
        )
        await self._audit.record(
            "escalation", escalation_id, "reject", self._operator, before=before, after=updated
        )
        return updated

    async def execute(self, escalation_id: int, lock_version: int) -> TicketEscalation:
        before, _ = await self._repo.get_by_id_optimistic(escalation_id)
        if before.escalation_status == EscalationStatus.EXECUTED.value:
            return before
        assert_escalation_transition(before.escalation_status, EscalationStatus.EXECUTED.value)
        updated = await self._repo.update(
            escalation_id,
            {
                "escalation_status": EscalationStatus.EXECUTED.value,
                "executed_at": utcnow(),
                "updated_by": self._operator,
            },
            lock_version,
        )
        await self._audit.record(
            "escalation", escalation_id, "execute", self._operator, before=before, after=updated
        )
        return updated

    @staticmethod
    def _validate_payload(payload: EscalationCreate) -> None:
        if payload.escalation_type not in enum_values(EscalationType):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法升级类型: {payload.escalation_type}")
        if not payload.to_level.strip():
            raise AppError(ErrorCode.BUSINESS_ERROR, "目标层级不能为空")
