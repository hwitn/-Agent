"""客户 / SLA 策略 / 服务合同 Service（Dev_A 主数据域）。

样板同 3d 首个 Service：构造注入 session + principal，内部 new 本域 Repository +
AuditService；写操作乐观锁（用客户端 lock_version 校验）+ 审计一行；分页返回
PageData，单对象返回 ORM 实体。

跨域只读：ServiceContractService 注入 Customer / Product / SlaPolicy Repository
（同 session），仅用于 FK 存在性校验，不写对方域数据。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode
from app.models.customers import Customer, ServiceContract, SlaPolicy
from app.models.enums import ContractLevel, ContractStatus, TicketPriority
from app.repositories.customers import (
    CustomerRepository,
    ServiceContractRepository,
    SlaPolicyRepository,
)
from app.repositories.master import ProductRepository
from app.services.audit import AuditService, snapshot
from app.services.base import BaseService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.response import PageData
    from app.schemas.auth import Principal
    from app.schemas.customers import (
        CustomerCreate,
        CustomerUpdate,
        ServiceContractCreate,
        ServiceContractUpdate,
        SlaPolicyCreate,
        SlaPolicyUpdate,
    )


def _enum_values(enum_cls: type[Any]) -> set[str]:
    return {e.value for e in enum_cls}


def _create_kwargs(payload: Any, operator: str) -> dict[str, Any]:
    kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
    kwargs["created_by"] = operator
    kwargs["updated_by"] = operator
    return kwargs


def _update_values(payload: Any, operator: str) -> dict[str, Any]:
    values = {
        k: v for k, v in payload.model_dump().items() if k != "lock_version" and v is not None
    }
    values["updated_by"] = operator
    return values


class CustomerService(BaseService["Customer"]):
    """客户主数据服务。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = CustomerRepository(session)
        self._audit = AuditService(session)
        self._contracts = ServiceContractRepository(session)

    async def identify(
        self,
        *,
        customer_no: str | None = None,
        contact_phone: str | None = None,
        contract_no: str | None = None,
        customer_name: str | None = None,
    ) -> dict[str, Any] | None:
        """按多维度识别客户（工具 1：identify_customer）。

        命中优先级：客户编码 → 联系电话 → 合同编号 → 客户名称（精确）。
        命中后附带该客户全部合同（按结束日期倒序），便于坐席一次性掌握服务范围。
        未命中返回 ``None``，由端点转为 404。
        """
        customer: Customer | None = None
        if customer_no:
            customer = await self._repo.get_by_customer_no(customer_no)
        if customer is None and contact_phone:
            customer = await self._repo.get_by_contact_phone(contact_phone)
        if customer is None and contract_no:
            contract = await self._contracts.get_by_contract_no(contract_no)
            if contract is not None:
                customer = await self._repo.get(contract.customer_id)
        if customer is None and customer_name:
            page = await self._repo.list(
                page=1, page_size=1, filters=[Customer.customer_name == customer_name]
            )
            if page.total > 0:
                customer = page.items[0]
        if customer is None:
            return None
        contracts = await self._contracts.list_by_customer_id(customer.id)
        return {
            "customer": snapshot(customer),
            "contracts": [snapshot(c) for c in contracts],
        }

    async def create(self, payload: CustomerCreate) -> Customer:
        if await self._repo.get_by_customer_no(payload.customer_no) is not None:
            raise AppError(ErrorCode.BUSINESS_ERROR, "客户编码已存在")
        customer = await self._repo.create(**_create_kwargs(payload, self._operator))
        await self._audit.record("customer", customer.id, "create", self._operator, after=customer)
        return customer

    async def update(self, customer_id: int, payload: CustomerUpdate) -> Customer:
        before, _ = await self._repo.get_by_id_optimistic(customer_id)
        updated = await self._repo.update(
            customer_id, _update_values(payload, self._operator), payload.lock_version
        )
        await self._audit.record(
            "customer", customer_id, "update", self._operator, before=before, after=updated
        )
        return updated

    async def delete(self, customer_id: int, lock_version: int) -> None:
        before, _ = await self._repo.get_by_id_optimistic(customer_id)
        await self._repo.soft_delete(customer_id, lock_version)
        await self._audit.record("customer", customer_id, "delete", self._operator, before=before)

    async def get(self, customer_id: int) -> Customer:
        return await self._repo.get_or_404(customer_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if keyword:
            like = f"%{keyword}%"
            filters.append(
                or_(
                    Customer.customer_no.ilike(like),
                    Customer.customer_name.ilike(like),
                    Customer.contact_phone.ilike(like),
                )
            )
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)


class SlaPolicyService(BaseService["SlaPolicy"]):
    """SLA 策略服务：编码唯一 + (合同等级, 优先级) 唯一。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = SlaPolicyRepository(session)
        self._audit = AuditService(session)

    async def _validate_payload(self, payload: SlaPolicyCreate) -> None:
        if payload.contract_level not in _enum_values(ContractLevel):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"无效的合同等级: {payload.contract_level}")
        if payload.ticket_priority not in _enum_values(TicketPriority):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"无效的工单优先级: {payload.ticket_priority}")

    async def create(self, payload: SlaPolicyCreate) -> SlaPolicy:
        await self._validate_payload(payload)
        code_hit = await self._repo.list(
            page=1, page_size=1, filters=[SlaPolicy.policy_code == payload.policy_code]
        )
        if code_hit.total > 0:
            raise AppError(ErrorCode.BUSINESS_ERROR, "SLA 策略编码已存在")
        pair_hit = await self._repo.list(
            page=1,
            page_size=1,
            filters=[
                SlaPolicy.contract_level == payload.contract_level,
                SlaPolicy.ticket_priority == payload.ticket_priority,
            ],
        )
        if pair_hit.total > 0:
            raise AppError(ErrorCode.BUSINESS_ERROR, "该合同等级与优先级的 SLA 策略已存在")
        policy = await self._repo.create(**_create_kwargs(payload, self._operator))
        await self._audit.record("sla_policy", policy.id, "create", self._operator, after=policy)
        return policy

    async def update(self, policy_id: int, payload: SlaPolicyUpdate) -> SlaPolicy:
        before, _ = await self._repo.get_by_id_optimistic(policy_id)
        updated = await self._repo.update(
            policy_id, _update_values(payload, self._operator), payload.lock_version
        )
        await self._audit.record(
            "sla_policy", policy_id, "update", self._operator, before=before, after=updated
        )
        return updated

    async def delete(self, policy_id: int, lock_version: int) -> None:
        before, _ = await self._repo.get_by_id_optimistic(policy_id)
        await self._repo.soft_delete(policy_id, lock_version)
        await self._audit.record("sla_policy", policy_id, "delete", self._operator, before=before)

    async def get(self, policy_id: int) -> SlaPolicy:
        return await self._repo.get_or_404(policy_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        contract_level: str | None = None,
        ticket_priority: str | None = None,
        is_active: bool | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if contract_level:
            filters.append(SlaPolicy.contract_level == contract_level)
        if ticket_priority:
            filters.append(SlaPolicy.ticket_priority == ticket_priority)
        if is_active is not None:
            filters.append(SlaPolicy.is_active.is_(is_active))
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)


class ServiceContractService(BaseService["ServiceContract"]):
    """服务合同服务：含跨域 FK 校验与日期/枚举校验。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = ServiceContractRepository(session)
        self._audit = AuditService(session)
        self._customers = CustomerRepository(session)
        self._products: ProductRepository = ProductRepository(session)
        self._sla_policies = SlaPolicyRepository(session)

    async def _validate_common(
        self,
        *,
        contract_level: str,
        contract_status: str | None,
        start_date: Any | None = None,
        end_date: Any | None = None,
    ) -> None:
        if contract_level not in _enum_values(ContractLevel):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"无效的合同等级: {contract_level}")
        if contract_status is not None and contract_status not in _enum_values(ContractStatus):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"无效的合同状态: {contract_status}")
        if start_date is not None and end_date is not None and start_date > end_date:
            raise AppError(ErrorCode.BUSINESS_ERROR, "合同开始日期不能晚于结束日期")

    async def create(self, payload: ServiceContractCreate) -> ServiceContract:
        await self._validate_common(
            contract_level=payload.contract_level,
            contract_status=payload.contract_status,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        await self._customers.get_or_404(payload.customer_id)
        if payload.product_id is not None:
            await self._products.get_or_404(payload.product_id)
        if payload.sla_policy_id is not None:
            await self._sla_policies.get_or_404(payload.sla_policy_id)
        no_hit = await self._repo.list(
            page=1, page_size=1, filters=[ServiceContract.contract_no == payload.contract_no]
        )
        if no_hit.total > 0:
            raise AppError(ErrorCode.BUSINESS_ERROR, "合同编号已存在")
        contract = await self._repo.create(**_create_kwargs(payload, self._operator))
        await self._audit.record(
            "service_contract", contract.id, "create", self._operator, after=contract
        )
        return contract

    async def update(self, contract_id: int, payload: ServiceContractUpdate) -> ServiceContract:
        before, _ = await self._repo.get_by_id_optimistic(contract_id)
        await self._validate_common(
            contract_level=before.contract_level,
            contract_status=payload.contract_status,
            start_date=before.start_date,
            end_date=payload.end_date,
        )
        if payload.sla_policy_id is not None:
            await self._sla_policies.get_or_404(payload.sla_policy_id)
        updated = await self._repo.update(
            contract_id, _update_values(payload, self._operator), payload.lock_version
        )
        await self._audit.record(
            "service_contract", contract_id, "update", self._operator, before=before, after=updated
        )
        return updated

    async def delete(self, contract_id: int, lock_version: int) -> None:
        before, _ = await self._repo.get_by_id_optimistic(contract_id)
        await self._repo.soft_delete(contract_id, lock_version)
        await self._audit.record(
            "service_contract", contract_id, "delete", self._operator, before=before
        )

    async def get(self, contract_id: int) -> ServiceContract:
        return await self._repo.get_or_404(contract_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        customer_id: int | None = None,
        contract_status: str | None = None,
        contract_level: str | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if customer_id is not None:
            filters.append(ServiceContract.customer_id == customer_id)
        if contract_status:
            filters.append(ServiceContract.contract_status == contract_status)
        if contract_level:
            filters.append(ServiceContract.contract_level == contract_level)
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)
