"""工单域 Service 单测共享造数工具。"""

from __future__ import annotations

from datetime import date

from app.schemas.auth import Principal
from app.schemas.customers import (
    CustomerCreate,
    ServiceContractCreate,
    SlaPolicyCreate,
)
from app.schemas.master import ProductCreate, StaffCreate
from app.schemas.tickets import TicketCreate
from app.schemas.users import UserCreate
from app.services.customers import (
    CustomerService,
    ServiceContractService,
    SlaPolicyService,
)
from app.services.master import ProductService, StaffService
from app.services.tickets import TicketService
from app.services.users import UserService

ADMIN = Principal(id=1, username="admin")


async def make_customer(db, no: str = "CU01") -> int:
    return (
        await CustomerService(db, ADMIN).create(
            CustomerCreate(customer_no=no, customer_name="客户" + no)
        )
    ).id


async def make_product(db, code: str = "PR01") -> int:
    return (
        await ProductService(db, ADMIN).create(
            ProductCreate(product_code=code, product_name="产品" + code, version="1.0")
        )
    ).id


async def make_user(db, username: str) -> int:
    return (
        await UserService(db, ADMIN).create(UserCreate(username=username, password="secret123"))
    ).id


async def make_staff(db, no: str = "ST01") -> int:
    uid = await make_user(db, "u_" + no)
    return (
        await StaffService(db, ADMIN).create(
            StaffCreate(user_id=uid, staff_no=no, real_name="员工" + no)
        )
    ).id


async def make_sla(db, level: str = "STANDARD", priority: str = "HIGH", minutes: int = 240) -> int:
    return (
        await SlaPolicyService(db, ADMIN).create(
            SlaPolicyCreate(
                policy_code=f"SLA-{level}-{priority}",
                policy_name=f"{level}/{priority}",
                contract_level=level,
                ticket_priority=priority,
                first_response_minutes=30,
                resolution_minutes=minutes,
            )
        )
    ).id


async def make_active_contract(
    db,
    customer_id: int,
    *,
    level: str = "STANDARD",
    categories: tuple[str, ...] = ("FAULT",),
    contract_no: str = "CT01",
    product_id: int | None = None,
    sla_policy_id: int | None = None,
) -> int:
    contract = await ServiceContractService(db, ADMIN).create(
        ServiceContractCreate(
            contract_no=contract_no,
            customer_id=customer_id,
            product_id=product_id,
            contract_level=level,
            contract_status="ACTIVE",
            sla_policy_id=sla_policy_id,
            coverage_scope={"categories": list(categories)},
            start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31),
        )
    )
    return contract.id


async def make_ticket(
    db,
    *,
    customer_id: int,
    contract_id: int | None = None,
    product_id: int | None = None,
    category: str = "FAULT",
    priority: str = "HIGH",
    title: str = "测试工单",
    need_confirmation: bool = True,
):
    return await TicketService(db, ADMIN).create(
        TicketCreate(
            title=title,
            customer_id=customer_id,
            contract_id=contract_id,
            product_id=product_id,
            category=category,
            ticket_priority=priority,
            need_confirmation=need_confirmation,
        )
    )
