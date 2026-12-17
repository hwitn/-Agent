"""Staff / Product Service 测试。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError, ConcurrencyConflictError, NotFoundError
from app.repositories.audit import AuditLogRepository
from app.schemas.auth import Principal
from app.schemas.master import ProductCreate, ProductUpdate, StaffCreate, StaffUpdate
from app.schemas.users import UserCreate
from app.services.master import ProductService, StaffService
from app.services.users import UserService

_ADMIN = Principal(id=1, username="admin")


def _staff_svc(db_session) -> StaffService:
    return StaffService(db_session, _ADMIN)


def _product_svc(db_session) -> ProductService:
    return ProductService(db_session, _ADMIN)


async def _make_user(db_session, username: str = "staffuser") -> int:
    return (
        await UserService(db_session, _ADMIN).create(
            UserCreate(username=username, password="secret123")
        )
    ).id


# ---------------- Staff ----------------


@pytest.mark.anyio
async def test_staff_create_and_audit(db_session) -> None:
    uid = await _make_user(db_session, "s01")
    staff = await _staff_svc(db_session).create(
        StaffCreate(user_id=uid, staff_no="ST01", real_name="张三")
    )
    assert staff.id is not None and staff.staff_status == "ONLINE"
    logs = await AuditLogRepository(db_session).list_by_entity("staff", staff.id)
    assert logs[0].action == "create" and logs[0].operator == "admin"


@pytest.mark.anyio
async def test_staff_missing_user_fails(db_session) -> None:
    with pytest.raises(NotFoundError):
        await _staff_svc(db_session).create(
            StaffCreate(user_id=999, staff_no="ST01", real_name="张三")
        )


@pytest.mark.anyio
async def test_staff_duplicate_user_fails(db_session) -> None:
    uid = await _make_user(db_session, "s01")
    await _staff_svc(db_session).create(StaffCreate(user_id=uid, staff_no="ST01", real_name="张三"))
    with pytest.raises(AppError, match="该用户已绑定员工档案"):
        await _staff_svc(db_session).create(
            StaffCreate(user_id=uid, staff_no="ST02", real_name="李四")
        )


@pytest.mark.anyio
async def test_staff_duplicate_no_fails(db_session) -> None:
    uid = await _make_user(db_session, "s01")
    await _staff_svc(db_session).create(StaffCreate(user_id=uid, staff_no="ST01", real_name="张三"))
    uid2 = await _make_user(db_session, "s02")
    with pytest.raises(AppError, match="员工工号已存在"):
        await _staff_svc(db_session).create(
            StaffCreate(user_id=uid2, staff_no="ST01", real_name="李四")
        )


@pytest.mark.anyio
async def test_staff_invalid_status_fails(db_session) -> None:
    uid = await _make_user(db_session, "s01")
    with pytest.raises(AppError, match="无效的员工状态"):
        await _staff_svc(db_session).create(
            StaffCreate(user_id=uid, staff_no="ST01", real_name="张三", staff_status="NOPE")
        )


@pytest.mark.anyio
async def test_staff_get_by_user_id(db_session) -> None:
    svc = _staff_svc(db_session)
    uid = await _make_user(db_session, "s01")
    assert await svc.get_by_user_id(uid) is None
    staff = await svc.create(StaffCreate(user_id=uid, staff_no="ST01", real_name="张三"))
    found = await svc.get_by_user_id(uid)
    assert found is not None and found.id == staff.id


@pytest.mark.anyio
async def test_staff_update_bumps_version(db_session) -> None:
    svc = _staff_svc(db_session)
    uid = await _make_user(db_session, "s01")
    staff = await svc.create(StaffCreate(user_id=uid, staff_no="ST01", real_name="张三"))
    old = int(staff.lock_version)
    updated = await svc.update(
        staff.id, StaffUpdate(lock_version=old, real_name="张三丰", staff_status="BUSY")
    )
    assert updated.real_name == "张三丰" and updated.staff_status == "BUSY"
    assert updated.lock_version == old + 1


@pytest.mark.anyio
async def test_staff_stale_version_conflicts(db_session) -> None:
    svc = _staff_svc(db_session)
    uid = await _make_user(db_session, "s01")
    staff = await svc.create(StaffCreate(user_id=uid, staff_no="ST01", real_name="张三"))
    stale = int(staff.lock_version)
    await svc.update(staff.id, StaffUpdate(lock_version=stale, real_name="A"))
    with pytest.raises(ConcurrencyConflictError):
        await svc.update(staff.id, StaffUpdate(lock_version=stale, real_name="B"))


@pytest.mark.anyio
async def test_staff_delete_excludes_from_list(db_session) -> None:
    svc = _staff_svc(db_session)
    uid = await _make_user(db_session, "s01")
    staff = await svc.create(StaffCreate(user_id=uid, staff_no="ST01", real_name="张三"))
    ver = int(staff.lock_version)
    await svc.delete(staff.id, ver)
    with pytest.raises(NotFoundError):
        await svc.get(staff.id)
    assert (await svc.list()).total == 0


# ---------------- Product ----------------


@pytest.mark.anyio
async def test_product_create_and_audit(db_session) -> None:
    product = await _product_svc(db_session).create(
        ProductCreate(product_code="PR01", product_name="路由器", version="1.0")
    )
    assert product.id is not None and product.product_status == "ACTIVE"
    logs = await AuditLogRepository(db_session).list_by_entity("product", product.id)
    assert logs[0].action == "create"


@pytest.mark.anyio
async def test_product_duplicate_code_fails(db_session) -> None:
    await _product_svc(db_session).create(
        ProductCreate(product_code="PR01", product_name="路由器", version="1.0")
    )
    with pytest.raises(AppError, match="产品编码已存在"):
        await _product_svc(db_session).create(
            ProductCreate(product_code="PR01", product_name="交换机", version="2.0")
        )


@pytest.mark.anyio
async def test_product_invalid_status_fails(db_session) -> None:
    with pytest.raises(AppError, match="无效的产品状态"):
        await _product_svc(db_session).create(
            ProductCreate(
                product_code="PR01", product_name="路由器", version="1.0", product_status="NOPE"
            )
        )


@pytest.mark.anyio
async def test_product_update_bumps_version(db_session) -> None:
    svc = _product_svc(db_session)
    product = await svc.create(
        ProductCreate(product_code="PR01", product_name="路由器", version="1.0")
    )
    old = int(product.lock_version)
    updated = await svc.update(
        product.id, ProductUpdate(lock_version=old, product_name="路由器Pro", version="1.1")
    )
    assert updated.product_name == "路由器Pro" and updated.version == "1.1"
    assert updated.lock_version == old + 1


@pytest.mark.anyio
async def test_product_list_keyword(db_session) -> None:
    svc = _product_svc(db_session)
    await svc.create(ProductCreate(product_code="PR01", product_name="路由器", version="1.0"))
    await svc.create(ProductCreate(product_code="PR02", product_name="交换机", version="1.0"))
    page = await svc.list(keyword="路由")
    assert page.total == 1 and page.items[0]["product_code"] == "PR01"
