"""服务请求 / 报障入库 Service（Dev_B 域，设计文档 11.11）。

客户报障原始入口记录，可衍生 0 或 1 条工单。``request_no`` 由编号生成器生成，
唯一性由 DB 唯一索引兜底。

写操作四件套：幂等（按 ``idempotency_key`` 去重）、超时先查状态、审计、权限在
API 层。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode, NotFoundError
from app.core.ids import generate_request_no
from app.models.enums import RequestChannel, RequestStatus, TicketCategory, TicketPriority
from app.models.service_requests import ServiceRequest
from app.repositories.customers import CustomerRepository, ServiceContractRepository
from app.repositories.master import ProductRepository
from app.repositories.requests import ServiceRequestRepository
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.ticket_flow import create_kwargs, enum_values

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.response import PageData
    from app.schemas.auth import Principal
    from app.schemas.tickets import ServiceRequestCreate


class ServiceRequestService(BaseService["ServiceRequest"]):
    """报障请求服务：入库 / 查询 / 关联工单。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = ServiceRequestRepository(session)
        self._customers = CustomerRepository(session)
        self._products = ProductRepository(session)
        self._contracts = ServiceContractRepository(session)
        self._audit = AuditService(session)

    # ---------------- 读 ----------------

    async def get(self, request_id: int) -> ServiceRequest:
        return await self._repo.get_or_404(request_id)

    async def get_by_request_no(self, request_no: str) -> ServiceRequest:
        request = await self._repo.get_by_request_no(request_no)
        if request is None:
            raise NotFoundError(f"报障请求不存在: {request_no}")
        return request

    async def list_by_customer(self, customer_id: int) -> builtins.list[ServiceRequest]:
        return await self._repo.list_by_customer_id(customer_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        request_status: str | None = None,
        customer_id: int | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if keyword:
            like = f"%{keyword}%"
            filters.append(
                or_(
                    ServiceRequest.request_no.ilike(like),
                    ServiceRequest.symptom.ilike(like),
                    ServiceRequest.contact_phone.ilike(like),
                )
            )
        if request_status:
            filters.append(ServiceRequest.request_status == request_status)
        if customer_id is not None:
            filters.append(ServiceRequest.customer_id == customer_id)
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)

    # ---------------- 写 ----------------

    async def create(self, payload: ServiceRequestCreate) -> ServiceRequest:
        if payload.idempotency_key:
            existing = await self._repo.get_by_idempotency_key(payload.idempotency_key)
            if existing is not None:
                return existing
        self._validate_payload(payload)
        if payload.customer_id is not None:
            await self._customers.get_or_404(payload.customer_id)
        if payload.product_id is not None:
            await self._products.get_or_404(payload.product_id)
        if payload.contract_id is not None:
            await self._contracts.get_or_404(payload.contract_id)
        kwargs = create_kwargs(payload, self._operator)
        kwargs["request_no"] = generate_request_no()
        kwargs["request_status"] = RequestStatus.NEW.value
        request = await self._repo.create(**kwargs)
        await self._audit.record(
            "service_request", request.id, "create", self._operator, after=request
        )
        return request

    async def link_ticket(self, request_id: int, ticket_id: int) -> ServiceRequest:
        """报障请求衍生工单后回填 ``ticket_id`` 并置状态 ``TICKET_CREATED``。"""
        before, _ = await self._repo.get_by_id_optimistic(request_id)
        if before.ticket_id == ticket_id:
            return before
        if before.ticket_id is not None:
            raise AppError(ErrorCode.BUSINESS_ERROR, "该报障请求已关联工单，不可重复关联")
        updated = await self._repo.update(
            request_id,
            {
                "ticket_id": ticket_id,
                "request_status": RequestStatus.TICKET_CREATED.value,
                "updated_by": self._operator,
            },
            int(before.lock_version),
        )
        await self._audit.record(
            "service_request",
            request_id,
            "link_ticket",
            self._operator,
            before=before,
            after=updated,
        )
        return updated

    async def triage(self, request_id: int, lock_version: int) -> ServiceRequest:
        before, _ = await self._repo.get_by_id_optimistic(request_id)
        if before.request_status == RequestStatus.TRIAGED.value:
            return before
        updated = await self._repo.update(
            request_id,
            {
                "request_status": RequestStatus.TRIAGED.value,
                "updated_by": self._operator,
            },
            lock_version,
        )
        await self._audit.record(
            "service_request", request_id, "triage", self._operator, before=before, after=updated
        )
        return updated

    async def classify(
        self, request_id: int, category: str, priority: str, lock_version: int
    ) -> ServiceRequest:
        """服务请求分类（工具 3：classify_service_request）。

        写入 ``category`` / ``priority`` 并将状态置为 ``TRIAGED``；分类与优先级
        经枚举校验，乐观锁防止并发覆盖。
        """
        if category not in enum_values(TicketCategory):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法工单类别: {category}")
        if priority not in enum_values(TicketPriority):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法工单优先级: {priority}")
        before, _ = await self._repo.get_by_id_optimistic(request_id)
        updated = await self._repo.update(
            request_id,
            {
                "category": category,
                "priority": priority,
                "request_status": RequestStatus.TRIAGED.value,
                "updated_by": self._operator,
            },
            lock_version,
        )
        await self._audit.record(
            "service_request", request_id, "classify", self._operator, before=before, after=updated
        )
        return updated

    @staticmethod
    def _validate_payload(payload: ServiceRequestCreate) -> None:
        if payload.channel not in enum_values(RequestChannel):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法报障渠道: {payload.channel}")
        if payload.category is not None and payload.category not in enum_values(TicketCategory):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法工单类别: {payload.category}")
        if payload.priority is not None and payload.priority not in enum_values(TicketPriority):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"非法工单优先级: {payload.priority}")
