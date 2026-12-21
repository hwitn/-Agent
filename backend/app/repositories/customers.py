"""客户 / SLA 策略 / 服务合同 Repository（Dev_A 主数据域）。

跨域只读暴露（供 Dev_B 调用，见 Dev_A.md / Dev_B.md 4.2）：
- ``CustomerRepository.get_by_customer_no`` / ``get_by_contact_phone``
- ``ServiceContractRepository.get_active``
"""

from __future__ import annotations

from sqlalchemy import select

from app.models.customers import Customer, ServiceContract, SlaPolicy
from app.models.enums import ContractStatus
from app.repositories.base import BaseRepository


class CustomerRepository(BaseRepository[Customer]):
    model = Customer

    async def get_by_customer_no(self, customer_no: str) -> Customer | None:
        stmt = (
            select(Customer)
            .where(Customer.customer_no == customer_no)
            .where(Customer.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def get_by_contact_phone(self, contact_phone: str) -> Customer | None:
        stmt = (
            select(Customer)
            .where(Customer.contact_phone == contact_phone)
            .where(Customer.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)


class SlaPolicyRepository(BaseRepository[SlaPolicy]):
    model = SlaPolicy

    async def get_active(self, contract_level: str, ticket_priority: str) -> SlaPolicy | None:
        stmt = (
            select(SlaPolicy)
            .where(SlaPolicy.contract_level == contract_level)
            .where(SlaPolicy.ticket_priority == ticket_priority)
            .where(SlaPolicy.is_active.is_(True))
            .where(SlaPolicy.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)


class ServiceContractRepository(BaseRepository[ServiceContract]):
    """合同 Repository；``get_active`` 为跨域只读方法，供 Dev_B 创建工单时校验。"""

    model = ServiceContract

    async def get_active(
        self, customer_id: int, *, product_id: int | None = None
    ) -> list[ServiceContract]:
        stmt = (
            select(ServiceContract)
            .where(ServiceContract.customer_id == customer_id)
            .where(ServiceContract.contract_status == ContractStatus.ACTIVE.value)
            .where(ServiceContract.is_deleted.is_(False))
        )
        if product_id is not None:
            stmt = stmt.where(ServiceContract.product_id == product_id)
        return list(
            (await self.session.execute(stmt.order_by(ServiceContract.end_date.desc())))
            .scalars()
            .all()
        )

    async def get_by_contract_no(self, contract_no: str) -> ServiceContract | None:
        stmt = (
            select(ServiceContract)
            .where(ServiceContract.contract_no == contract_no)
            .where(ServiceContract.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def list_by_customer_id(self, customer_id: int) -> list[ServiceContract]:
        stmt = (
            select(ServiceContract)
            .where(ServiceContract.customer_id == customer_id)
            .where(ServiceContract.is_deleted.is_(False))
            .order_by(ServiceContract.end_date.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
