"""工单核心 Service（Dev_B 域）。

写操作四件套（阶段 3d 要求）：
- 幂等：create 按 ``idempotency_key`` 去重；状态流转若已处于目标态则直接返回；
  派单若当前有效派单已指向同一处理人则不重复写。
- 超时先查状态：每次写前通过 ``get_by_id_optimistic`` 重读当前状态，再经
  ``ticket_state_machine`` 断言合法转换。
- 审计：每个写方法显式调 ``AuditService.record`` 一行，before/after 快照。
- 权限：角色门控在 API 依赖层（``require_roles``）落地，本层只记录 operator。

状态变更集中落 ``ticket_status_history``（追加表，仅 INSERT），禁止直接 UPDATE
``ticket_status``；合同外服务（非 ACTIVE / 超范围）在创建时拒绝。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode
from app.core.ids import generate_ticket_no
from app.core.security import as_utc_aware, utcnow
from app.models.enums import (
    AssignmentStatus,
    ConfirmationStatus,
    ContractStatus,
    EscalationStatus,
    TicketCategory,
    TicketPriority,
    TicketStatus,
)
from app.models.service_tickets import ServiceTicket
from app.repositories.assignments import AssignmentRepository
from app.repositories.customers import (
    CustomerRepository,
    ServiceContractRepository,
    SlaPolicyRepository,
)
from app.repositories.escalations import TicketEscalationRepository
from app.repositories.master import ProductRepository, StaffRepository
from app.repositories.status_history import TicketStatusHistoryRepository
from app.repositories.tickets import TicketMessageRepository, TicketRepository
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import (
    create_kwargs,
    enum_values,
    record_status_history,
    transition_ticket_status,
    update_values,
)
from app.services.ticket_state_machine import (
    assert_ticket_transition,
    compute_sla_deadline,
    is_ticket_terminal,
)

if TYPE_CHECKING:
    import builtins
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.response import PageData
    from app.schemas.auth import Principal
    from app.schemas.tickets import (
        TicketAssign,
        TicketClose,
        TicketCreate,
        TicketReopen,
        TicketStateChange,
        TicketTriage,
        TicketUpdate,
    )

_ASSIGNABLE_STATUSES = frozenset(
    {
        TicketStatus.TRIAGED.value,
        TicketStatus.ASSIGNED.value,
        TicketStatus.IN_PROGRESS.value,
        TicketStatus.ESCALATED.value,
    }
)


class TicketService(BaseService["ServiceTicket"]):
    """服务工单核心服务：状态机集中校验 + SLA + 写操作四件套。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = TicketRepository(session)
        self._messages = TicketMessageRepository(session)
        self._audit = AuditService(session)
        self._history = TicketStatusHistoryRepository(session)
        self._assignments = AssignmentRepository(session)
        self._escalations = TicketEscalationRepository(session)
        self._customers = CustomerRepository(session)
        self._contracts = ServiceContractRepository(session)
        self._sla = SlaPolicyRepository(session)
        self._products = ProductRepository(session)
        self._staff = StaffRepository(session)

    # ---------------- 读 ----------------

    async def get(self, ticket_id: int) -> ServiceTicket:
        return await self._repo.get_or_404(ticket_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        ticket_status: str | None = None,
        ticket_priority: str | None = None,
        customer_id: int | None = None,
        assigned_staff_id: int | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if keyword:
            like = f"%{keyword}%"
            filters.append(
                or_(ServiceTicket.ticket_no.ilike(like), ServiceTicket.title.ilike(like))
            )
        if ticket_status:
            filters.append(ServiceTicket.ticket_status == ticket_status)
        if ticket_priority:
            filters.append(ServiceTicket.ticket_priority == ticket_priority)
        if customer_id is not None:
            filters.append(ServiceTicket.customer_id == customer_id)
        if assigned_staff_id is not None:
            filters.append(ServiceTicket.assigned_staff_id == assigned_staff_id)
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)

    async def get_status_history(self, ticket_id: int) -> builtins.list[Any]:
        await self._repo.get_or_404(ticket_id)
        return await self._history.list_by_ticket_id(ticket_id)

    async def list_messages(self, ticket_id: int) -> builtins.list[Any]:
        await self._repo.get_or_404(ticket_id)
        return await self._messages.list_by_ticket_id(ticket_id)

    async def check_sla(self, ticket_id: int) -> dict[str, Any]:
        """查询工单 SLA 时限与是否超时（工具 13：check_sla_deadline）。

        复用创建时已落库的 ``sla_due_at``，并回填合同等级，供坐席 / Agent 判断
        是否需要升级或催办。
        """
        ticket = await self._repo.get_or_404(ticket_id)
        now = utcnow()
        due_at = ticket.sla_due_at
        if due_at is not None:
            due_at = as_utc_aware(due_at)
        contract_level: str | None = None
        if ticket.contract_id is not None:
            contract = await self._contracts.get(ticket.contract_id)
            if contract is not None:
                contract_level = contract.contract_level
        return {
            "ticket_id": ticket.id,
            "ticket_no": ticket.ticket_no,
            "ticket_status": ticket.ticket_status,
            "ticket_priority": ticket.ticket_priority,
            "contract_level": contract_level,
            "sla_policy_id": ticket.sla_policy_id,
            "sla_due_at": due_at.isoformat() if due_at is not None else None,
            "is_overdue": due_at is not None and due_at < now,
            "checked_at": now.isoformat(),
        }

    # ---------------- 写：创建 / 更新 ----------------

    async def create(self, payload: TicketCreate) -> ServiceTicket:
        if payload.idempotency_key:
            existing = await self._repo.get_by_idempotency_key(payload.idempotency_key)
            if existing is not None:
                return existing
        self._validate_category_priority(payload.category, payload.ticket_priority)
        await self._customers.get_or_404(payload.customer_id)
        if payload.product_id is not None:
            await self._products.get_or_404(payload.product_id)
        contract_level = await self._resolve_contract_level(payload)
        sla_policy_id, sla_due_at = await self._compute_sla(contract_level, payload.ticket_priority)

        kwargs = create_kwargs(payload, self._operator)
        kwargs["ticket_no"] = generate_ticket_no()
        kwargs["ticket_status"] = TicketStatus.OPEN.value
        kwargs["sla_policy_id"] = sla_policy_id
        kwargs["sla_due_at"] = sla_due_at
        ticket = await self._repo.create(**kwargs)
        await record_status_history(
            self._session,
            ticket.id,
            None,
            TicketStatus.OPEN.value,
            operator=self._operator,
            reason="创建工单",
        )
        await self._audit.record("ticket", ticket.id, "create", self._operator, after=ticket)
        return ticket

    async def update(self, ticket_id: int, payload: TicketUpdate) -> ServiceTicket:
        before, _ = await self._repo.get_by_id_optimistic(ticket_id)
        category = payload.category if payload.category is not None else before.category
        priority = (
            payload.ticket_priority
            if payload.ticket_priority is not None
            else before.ticket_priority
        )
        self._validate_category_priority(category, priority)
        updated = await self._repo.update(
            ticket_id, update_values(payload, self._operator), payload.lock_version
        )
        await self._audit.record(
            "ticket", ticket_id, "update", self._operator, before=before, after=updated
        )
        return updated

    # ---------------- 写：状态流转 ----------------

    async def triage(self, ticket_id: int, payload: TicketTriage) -> ServiceTicket:
        self._validate_category_priority(payload.category, payload.ticket_priority)
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if ticket.ticket_status == TicketStatus.TRIAGED.value:
            return ticket
        assert_ticket_transition(ticket.ticket_status, TicketStatus.TRIAGED.value)
        values = update_values(payload, self._operator, exclude={"reason"})
        values["ticket_status"] = TicketStatus.TRIAGED.value
        updated = await self._repo.update(ticket_id, values, payload.lock_version)
        await record_status_history(
            self._session,
            ticket_id,
            ticket.ticket_status,
            TicketStatus.TRIAGED.value,
            operator=self._operator,
            reason=payload.reason or "分诊",
        )
        await self._audit.record(
            "ticket", ticket_id, "triage", self._operator, before=ticket, after=updated
        )
        return updated

    async def assign(self, ticket_id: int, payload: TicketAssign) -> ServiceTicket:
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if ticket.ticket_status not in _ASSIGNABLE_STATUSES:
            raise AppError(
                ErrorCode.STATE_TRANSITION_INVALID,
                f"当前工单状态 {ticket.ticket_status} 不可派单",
            )
        await self._staff.get_or_404(payload.to_staff_id)
        current = await self._assignments.get_current(ticket_id)
        if (
            current is not None
            and current.to_staff_id == payload.to_staff_id
            and current.assignment_status
            in (AssignmentStatus.PENDING.value, AssignmentStatus.ACCEPTED.value)
        ):
            return ticket
        await self._assignments.clear_current(ticket_id)
        await self._assignments.create(
            ticket_id=ticket_id,
            from_staff_id=payload.from_staff_id,
            to_staff_id=payload.to_staff_id,
            assigned_by=self._operator,
            assignment_status=AssignmentStatus.PENDING.value,
            reason=payload.reason,
            is_current=True,
            created_by=self._operator,
        )
        values: dict[str, Any] = {
            "assigned_staff_id": payload.to_staff_id,
            "updated_by": self._operator,
        }
        changed = False
        if ticket.ticket_status == TicketStatus.TRIAGED.value:
            values["ticket_status"] = TicketStatus.ASSIGNED.value
            changed = True
        updated = await self._repo.update(ticket_id, values, payload.lock_version)
        if changed:
            await record_status_history(
                self._session,
                ticket_id,
                ticket.ticket_status,
                TicketStatus.ASSIGNED.value,
                operator=self._operator,
                reason=payload.reason or "派单",
            )
        await self._audit.record(
            "ticket", ticket_id, "assign", self._operator, before=ticket, after=updated
        )
        return updated

    async def start_progress(self, ticket_id: int, payload: TicketStateChange) -> ServiceTicket:
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if ticket.ticket_status == TicketStatus.IN_PROGRESS.value:
            return ticket
        assert_ticket_transition(ticket.ticket_status, TicketStatus.IN_PROGRESS.value)
        values: dict[str, Any] = {
            "ticket_status": TicketStatus.IN_PROGRESS.value,
            "updated_by": self._operator,
        }
        if ticket.first_response_at is None:
            values["first_response_at"] = utcnow()
        updated = await self._repo.update(ticket_id, values, payload.lock_version)
        await record_status_history(
            self._session,
            ticket_id,
            ticket.ticket_status,
            TicketStatus.IN_PROGRESS.value,
            operator=self._operator,
            reason=payload.reason or "接单开始处理",
        )
        await self._audit.record(
            "ticket", ticket_id, "start", self._operator, before=ticket, after=updated
        )
        return updated

    async def request_confirmation(
        self, ticket_id: int, payload: TicketStateChange
    ) -> ServiceTicket:
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if ticket.ticket_status == TicketStatus.PENDING_CONFIRMATION.value:
            return ticket
        assert_ticket_transition(ticket.ticket_status, TicketStatus.PENDING_CONFIRMATION.value)
        updated = await self._repo.update(
            ticket_id,
            {
                "ticket_status": TicketStatus.PENDING_CONFIRMATION.value,
                "resolved_at": utcnow(),
                "updated_by": self._operator,
            },
            payload.lock_version,
        )
        await record_status_history(
            self._session,
            ticket_id,
            ticket.ticket_status,
            TicketStatus.PENDING_CONFIRMATION.value,
            operator=self._operator,
            reason=payload.reason or "服务完成，请求客户确认",
        )
        await self._audit.record(
            "ticket",
            ticket_id,
            "request_confirmation",
            self._operator,
            before=ticket,
            after=updated,
        )
        return updated

    async def close(self, ticket_id: int, payload: TicketClose) -> ServiceTicket:
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if ticket.ticket_status == TicketStatus.CLOSED.value:
            return ticket
        assert_ticket_transition(ticket.ticket_status, TicketStatus.CLOSED.value)
        await self._assert_no_unresolved_escalation(ticket_id)
        if (
            ticket.need_confirmation
            and ticket.confirmation_status != ConfirmationStatus.CONFIRMED.value
        ):
            raise AppError(ErrorCode.BUSINESS_ERROR, "客户尚未确认，不可关闭工单")
        updated = await self._repo.update(
            ticket_id,
            {
                "ticket_status": TicketStatus.CLOSED.value,
                "closed_at": utcnow(),
                "updated_by": self._operator,
            },
            payload.lock_version,
        )
        await record_status_history(
            self._session,
            ticket_id,
            ticket.ticket_status,
            TicketStatus.CLOSED.value,
            operator=self._operator,
            reason=payload.reason or "关闭工单",
        )
        await self._audit.record(
            "ticket", ticket_id, "close", self._operator, before=ticket, after=updated
        )
        return updated

    async def reopen(self, ticket_id: int, payload: TicketReopen) -> ServiceTicket:
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if ticket.ticket_status != TicketStatus.CLOSED.value:
            raise AppError(
                ErrorCode.STATE_TRANSITION_INVALID,
                f"仅已关闭工单可重开，当前状态: {ticket.ticket_status}",
            )
        first = await self._repo.update(
            ticket_id,
            {
                "ticket_status": TicketStatus.REOPENED.value,
                "reopen_count": ticket.reopen_count + 1,
                "confirmation_status": None,
                "updated_by": self._operator,
            },
            payload.lock_version,
        )
        await record_status_history(
            self._session,
            ticket_id,
            ticket.ticket_status,
            TicketStatus.REOPENED.value,
            operator=self._operator,
            reason=payload.reopen_reason,
        )
        updated = await self._repo.update(
            ticket_id,
            {
                "ticket_status": TicketStatus.IN_PROGRESS.value,
                "updated_by": self._operator,
            },
            int(first.lock_version),
        )
        await record_status_history(
            self._session,
            ticket_id,
            TicketStatus.REOPENED.value,
            TicketStatus.IN_PROGRESS.value,
            operator=self._operator,
            reason=payload.reopen_reason,
        )
        await self._audit.record(
            "ticket", ticket_id, "reopen", self._operator, before=ticket, after=updated
        )
        return updated

    async def cancel(self, ticket_id: int, payload: TicketStateChange) -> ServiceTicket:
        ticket, _ = await self._repo.get_by_id_optimistic(ticket_id)
        if is_ticket_terminal(ticket.ticket_status):
            return ticket
        updated = await transition_ticket_status(
            self._session,
            ticket,
            TicketStatus.CANCELLED.value,
            reason=payload.reason or "取消工单",
            operator=self._operator,
            expected_version=payload.lock_version,
        )
        await self._audit.record(
            "ticket", ticket_id, "cancel", self._operator, before=ticket, after=updated
        )
        return updated

    # ---------------- 内部辅助 ----------------

    async def _resolve_contract_level(self, payload: TicketCreate) -> str | None:
        if payload.contract_id is None:
            return None
        contract = await self._contracts.get_or_404(payload.contract_id)
        if contract.contract_status != ContractStatus.ACTIVE.value:
            raise AppError(ErrorCode.BUSINESS_ERROR, "合同非生效状态，不可创建工单")
        self._check_coverage(contract.coverage_scope, payload.category)
        return contract.contract_level

    @staticmethod
    def _check_coverage(coverage_scope: Any, category: str) -> None:
        if not isinstance(coverage_scope, dict):
            return
        categories = coverage_scope.get("categories")
        if isinstance(categories, list) and categories and category not in categories:
            raise AppError(ErrorCode.BUSINESS_ERROR, f"合同服务范围不覆盖该工单类别: {category}")

    async def _compute_sla(
        self, contract_level: str | None, priority: str
    ) -> tuple[int | None, datetime | None]:
        if contract_level is None:
            return None, None
        sla = await self._sla.get_active(contract_level, priority)
        if sla is None:
            return None, None
        due_at = compute_sla_deadline(utcnow(), int(sla.resolution_minutes))
        return sla.id, due_at

    async def _assert_no_unresolved_escalation(self, ticket_id: int) -> None:
        unresolved = {EscalationStatus.REQUESTED.value, EscalationStatus.APPROVED.value}
        for esc in await self._escalations.list_by_ticket_id(ticket_id):
            if esc.escalation_status in unresolved:
                raise AppError(ErrorCode.BUSINESS_ERROR, "存在未处理的升级申请，不可关闭工单")

    @staticmethod
    def _validate_category_priority(category: str, priority: str) -> None:
        if category not in enum_values(TicketCategory):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法工单类别: {category}")
        if priority not in enum_values(TicketPriority):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法工单优先级: {priority}")
