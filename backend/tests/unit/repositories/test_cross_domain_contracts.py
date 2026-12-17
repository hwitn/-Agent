"""跨域只读契约测试（对齐 Dev_A.md / Dev_B.md 4.2 节）。

验证双方暴露的只读方法语义正确，且调用方无需 import 对方 Model 即可拿到数据。
覆盖：
- Dev_A → Dev_B：CustomerRepository.get_by_customer_no / get_by_contact_phone、
  ServiceContractRepository.get_active、ProductRepository.get_by_product_code；
- Dev_B → Dev_A：TicketRepository.get_status / get_ticket_created_at、
  AssignmentRepository.count_open_tickets / get_active_load。
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import pytest
from app.models.enums import AssignmentStatus, ContractStatus, TicketStatus
from app.repositories.assignments import AssignmentRepository
from app.repositories.customers import CustomerRepository, ServiceContractRepository
from app.repositories.master import ProductRepository
from app.repositories.tickets import TicketRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_customer_readonly_methods(db_session: AsyncSession) -> None:
    repo = CustomerRepository(db_session)
    await repo.create(
        customer_no="C001",
        customer_name="ACME",
        contact_phone="13800000000",
    )

    by_no = await repo.get_by_customer_no("C001")
    assert by_no is not None and by_no.customer_name == "ACME"

    by_phone = await repo.get_by_contact_phone("13800000000")
    assert by_phone is not None and by_phone.customer_no == "C001"

    assert (await repo.get_by_customer_no("NOPE")) is None


@pytest.mark.asyncio
async def test_contract_get_active_filters_status_and_product(
    db_session: AsyncSession,
) -> None:
    contracts = ServiceContractRepository(db_session)
    common = dict(
        contract_level="STANDARD",
        start_date=date(2025, 1, 1),
        end_date=date(2026, 1, 1),
    )
    await contracts.create(
        contract_no="CT-A1", customer_id=1, contract_status=ContractStatus.ACTIVE.value, **common
    )
    await contracts.create(
        contract_no="CT-A2",
        customer_id=1,
        contract_status=ContractStatus.ACTIVE.value,
        product_id=5,
        **common,
    )
    await contracts.create(
        contract_no="CT-D1", customer_id=1, contract_status=ContractStatus.DRAFT.value, **common
    )
    await contracts.create(
        contract_no="CT-X1", customer_id=2, contract_status=ContractStatus.ACTIVE.value, **common
    )

    active_for_c1 = await contracts.get_active(customer_id=1)
    assert {c.contract_no for c in active_for_c1} == {"CT-A1", "CT-A2"}

    with_product = await contracts.get_active(customer_id=1, product_id=5)
    assert [c.contract_no for c in with_product] == ["CT-A2"]

    assert await contracts.get_active(customer_id=1, product_id=999) == []


@pytest.mark.asyncio
async def test_product_get_by_product_code(db_session: AsyncSession) -> None:
    repo = ProductRepository(db_session)
    await repo.create(product_code="P-100", product_name="Router X", version="1.0")

    p = await repo.get_by_product_code("P-100")
    assert p is not None and p.product_name == "Router X"
    assert (await repo.get_by_product_code("MISSING")) is None


@pytest.mark.asyncio
async def test_ticket_status_and_created_at_readonly(db_session: AsyncSession) -> None:
    repo = TicketRepository(db_session)
    ticket = await repo.create(
        ticket_no="TK-001",
        title="无法登录",
        customer_id=1,
        category="FAULT",
        ticket_priority="HIGH",
    )

    assert (await repo.get_status(ticket.id)) == TicketStatus.OPEN.value
    created_at = await repo.get_ticket_created_at(ticket.id)
    assert created_at is not None and created_at == ticket.created_at

    assert (await repo.get_status(999_999)) is None
    assert (await repo.get_ticket_created_at(999_999)) is None


@pytest.mark.asyncio
async def test_assignment_count_open_tickets_filters_current_and_active_status(
    db_session: AsyncSession,
) -> None:
    repo = AssignmentRepository(db_session)

    await repo.create(ticket_id=1, to_staff_id=100, assigned_by="sys", is_current=True)
    await repo.create(
        ticket_id=2,
        to_staff_id=100,
        assigned_by="sys",
        is_current=True,
        assignment_status=AssignmentStatus.ACCEPTED.value,
    )
    await repo.create(ticket_id=3, to_staff_id=100, assigned_by="sys", is_current=False)
    await repo.create(
        ticket_id=4,
        to_staff_id=100,
        assigned_by="sys",
        is_current=True,
        assignment_status=AssignmentStatus.REJECTED.value,
    )
    await repo.create(ticket_id=5, to_staff_id=200, assigned_by="sys", is_current=True)

    assert await repo.count_open_tickets(100) == 2
    assert await repo.get_active_load(100) == 2
    assert await repo.count_open_tickets(200) == 1
    assert await repo.count_open_tickets(999) == 0
