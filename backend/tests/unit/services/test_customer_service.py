"""Customer / SlaPolicy / ServiceContract Service 测试。"""

from __future__ import annotations

from datetime import date

import pytest
from app.core.exceptions import AppError, ConcurrencyConflictError, NotFoundError
from app.repositories.audit import AuditLogRepository
from app.schemas.auth import Principal
from app.schemas.customers import (
    CustomerCreate,
    CustomerUpdate,
    ServiceContractCreate,
    ServiceContractUpdate,
    SlaPolicyCreate,
    SlaPolicyUpdate,
)
from app.schemas.master import ProductCreate
from app.services.customers import (
    CustomerService,
    ServiceContractService,
    SlaPolicyService,
)
from app.services.master import ProductService

_ADMIN = Principal(id=1, username="admin")


def _customer_svc(db_session) -> CustomerService:
    return CustomerService(db_session, _ADMIN)


def _sla_svc(db_session) -> SlaPolicyService:
    return SlaPolicyService(db_session, _ADMIN)


def _contract_svc(db_session) -> ServiceContractService:
    return ServiceContractService(db_session, _ADMIN)


async def _make_customer(db_session, no: str = "CU01") -> int:
    return (
        await _customer_svc(db_session).create(
            CustomerCreate(customer_no=no, customer_name="客户" + no)
        )
    ).id


async def _make_product(db_session, code: str = "PR01") -> int:
    return (
        await ProductService(db_session, _ADMIN).create(
            ProductCreate(product_code=code, product_name="产品" + code, version="1.0")
        )
    ).id


async def _make_sla(db_session, level: str = "STANDARD", priority: str = "HIGH") -> int:
    return (
        await _sla_svc(db_session).create(
            SlaPolicyCreate(
                policy_code=f"SLA-{level}-{priority}",
                policy_name=f"{level}/{priority}",
                contract_level=level,
                ticket_priority=priority,
                first_response_minutes=30,
                resolution_minutes=240,
            )
        )
    ).id


# ---------------- Customer ----------------


@pytest.mark.anyio
async def test_customer_create_and_audit(db_session) -> None:
    customer = await _customer_svc(db_session).create(
        CustomerCreate(customer_no="CU01", customer_name="Acme")
    )
    assert customer.id is not None and customer.customer_type == "ENTERPRISE"
    logs = await AuditLogRepository(db_session).list_by_entity("customer", customer.id)
    assert logs[0].action == "create" and logs[0].operator == "admin"


@pytest.mark.anyio
async def test_customer_duplicate_no_fails(db_session) -> None:
    await _make_customer(db_session, "CU01")
    with pytest.raises(AppError, match="客户编码已存在"):
        await _customer_svc(db_session).create(
            CustomerCreate(customer_no="CU01", customer_name="Other")
        )


@pytest.mark.anyio
async def test_customer_get_404(db_session) -> None:
    with pytest.raises(NotFoundError):
        await _customer_svc(db_session).get(999)


@pytest.mark.anyio
async def test_customer_list_keyword(db_session) -> None:
    svc = _customer_svc(db_session)
    await _make_customer(db_session, "CU01")
    await _make_customer(db_session, "CU02")
    page = await svc.list(keyword="CU01")
    assert page.total == 1 and page.items[0]["customer_no"] == "CU01"


@pytest.mark.anyio
async def test_customer_update_bumps_version(db_session) -> None:
    svc = _customer_svc(db_session)
    cid = await _make_customer(db_session, "CU01")
    old = int((await svc.get(cid)).lock_version)
    updated = await svc.update(cid, CustomerUpdate(lock_version=old, customer_name="Y"))
    assert updated.customer_name == "Y" and updated.lock_version == old + 1


@pytest.mark.anyio
async def test_customer_stale_version_conflicts(db_session) -> None:
    svc = _customer_svc(db_session)
    cid = await _make_customer(db_session, "CU01")
    stale = int((await svc.get(cid)).lock_version)
    await svc.update(cid, CustomerUpdate(lock_version=stale, customer_name="A"))
    with pytest.raises(ConcurrencyConflictError):
        await svc.update(cid, CustomerUpdate(lock_version=stale, customer_name="B"))


@pytest.mark.anyio
async def test_customer_delete_excludes_from_list(db_session) -> None:
    svc = _customer_svc(db_session)
    cid = await _make_customer(db_session, "CU01")
    ver = int((await svc.get(cid)).lock_version)
    await svc.delete(cid, ver)
    with pytest.raises(NotFoundError):
        await svc.get(cid)
    assert (await svc.list()).total == 0


# ---------------- SlaPolicy ----------------


@pytest.mark.anyio
async def test_sla_create_invalid_level_fails(db_session) -> None:
    with pytest.raises(AppError, match="无效的合同等级"):
        await _sla_svc(db_session).create(
            SlaPolicyCreate(
                policy_code="SLA-BAD",
                policy_name="x",
                contract_level="NOPE",
                ticket_priority="HIGH",
                first_response_minutes=10,
                resolution_minutes=60,
            )
        )


@pytest.mark.anyio
async def test_sla_duplicate_pair_fails(db_session) -> None:
    await _make_sla(db_session, "STANDARD", "HIGH")
    with pytest.raises(AppError, match="SLA 策略已存在"):
        await _sla_svc(db_session).create(
            SlaPolicyCreate(
                policy_code="SLA-OTHER",
                policy_name="x",
                contract_level="STANDARD",
                ticket_priority="HIGH",
                first_response_minutes=10,
                resolution_minutes=60,
            )
        )


@pytest.mark.anyio
async def test_sla_duplicate_code_fails(db_session) -> None:
    await _make_sla(db_session, "STANDARD", "HIGH")
    with pytest.raises(AppError, match="SLA 策略编码已存在"):
        await _make_sla(db_session, "STANDARD", "HIGH")


@pytest.mark.anyio
async def test_sla_update(db_session) -> None:
    svc = _sla_svc(db_session)
    pid = await _make_sla(db_session, "STANDARD", "MEDIUM")
    old = int((await svc.get(pid)).lock_version)
    updated = await svc.update(pid, SlaPolicyUpdate(lock_version=old, first_response_minutes=15))
    assert updated.first_response_minutes == 15 and updated.lock_version == old + 1


# ---------------- ServiceContract ----------------


@pytest.mark.anyio
async def test_contract_create_with_fks(db_session) -> None:
    cid = await _make_customer(db_session, "CU01")
    pid = await _make_product(db_session, "PR01")
    sid = await _make_sla(db_session, "STANDARD", "HIGH")
    contract = await _contract_svc(db_session).create(
        ServiceContractCreate(
            contract_no="CT01",
            customer_id=cid,
            product_id=pid,
            contract_level="STANDARD",
            sla_policy_id=sid,
            start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31),
        )
    )
    assert contract.id is not None and contract.contract_status == "DRAFT"
    logs = await AuditLogRepository(db_session).list_by_entity("service_contract", contract.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_contract_missing_customer_fails(db_session) -> None:
    with pytest.raises(NotFoundError):
        await _contract_svc(db_session).create(
            ServiceContractCreate(
                contract_no="CT01",
                customer_id=999,
                contract_level="STANDARD",
                start_date=date(2025, 1, 1),
                end_date=date(2025, 12, 31),
            )
        )


@pytest.mark.anyio
async def test_contract_bad_date_range_fails(db_session) -> None:
    cid = await _make_customer(db_session, "CU01")
    with pytest.raises(AppError, match="开始日期不能晚于结束日期"):
        await _contract_svc(db_session).create(
            ServiceContractCreate(
                contract_no="CT01",
                customer_id=cid,
                contract_level="STANDARD",
                start_date=date(2025, 12, 31),
                end_date=date(2025, 1, 1),
            )
        )


@pytest.mark.anyio
async def test_contract_duplicate_no_fails(db_session) -> None:
    cid = await _make_customer(db_session, "CU01")
    payload = ServiceContractCreate(
        contract_no="CT01",
        customer_id=cid,
        contract_level="STANDARD",
        start_date=date(2025, 1, 1),
        end_date=date(2025, 12, 31),
    )
    await _contract_svc(db_session).create(payload)
    with pytest.raises(AppError, match="合同编号已存在"):
        await _contract_svc(db_session).create(payload)


@pytest.mark.anyio
async def test_contract_update_status(db_session) -> None:
    svc = _contract_svc(db_session)
    cid = await _make_customer(db_session, "CU01")
    contract = await svc.create(
        ServiceContractCreate(
            contract_no="CT01",
            customer_id=cid,
            contract_level="STANDARD",
            start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31),
        )
    )
    old = int(contract.lock_version)
    updated = await svc.update(
        contract.id, ServiceContractUpdate(lock_version=old, contract_status="ACTIVE")
    )
    assert updated.contract_status == "ACTIVE" and updated.lock_version == old + 1
