"""BaseRepository 行为测试：默认值、分页、软删除过滤、乐观锁更新/冲突/未找到。

以 RoleRepository 为 AuditMixin 业务表代表（role_code 唯一、role_name 必填，
其余审计字段均有 default，适合做纯 CRUD 验证）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from app.core.exceptions import ConcurrencyConflictError, NotFoundError
from app.repositories.auth import RoleRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_create_returns_entity_with_audit_defaults(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    role = await repo.create(role_code="admin", role_name="管理员")

    assert role.id is not None
    assert role.role_code == "admin"
    assert role.lock_version == 0
    assert role.is_deleted is False


@pytest.mark.asyncio
async def test_get_and_not_found(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    role = await repo.create(role_code="r1", role_name="R1")

    assert (await repo.get(role.id)) is role
    assert (await repo.get(999_999)) is None

    with pytest.raises(NotFoundError):
        await repo.get_or_404(999_999)


@pytest.mark.asyncio
async def test_list_pagination(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    for i in range(3):
        await repo.create(role_code=f"r{i}", role_name=f"Role {i}")

    page1 = await repo.list(page=1, page_size=2)
    assert page1.total == 3
    assert len(page1.items) == 2

    page2 = await repo.list(page=2, page_size=2)
    assert len(page2.items) == 1


@pytest.mark.asyncio
async def test_soft_delete_is_filtered_from_reads(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    keep = await repo.create(role_code="keep", role_name="keep")
    gone = await repo.create(role_code="gone", role_name="gone")

    await repo.soft_delete(gone.id, expected_version=0)

    assert (await repo.get(gone.id)) is None
    assert (await repo.get(gone.id, include_deleted=True)) is not None
    assert (await repo.get(keep.id)) is not None

    result = await repo.list()
    assert result.total == 1
    assert result.items[0].id == keep.id


@pytest.mark.asyncio
async def test_soft_delete_conflict_when_version_stale(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    role = await repo.create(role_code="r", role_name="R")

    with pytest.raises(ConcurrencyConflictError):
        await repo.soft_delete(role.id, expected_version=999)

    assert (await repo.get(role.id)) is not None


@pytest.mark.asyncio
async def test_update_with_optimistic_lock_increments_version(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    role = await repo.create(role_code="r", role_name="old")

    _, version = await repo.get_by_id_optimistic(role.id)
    assert version == 0

    updated = await repo.update(role.id, {"role_name": "new"}, expected_version=version)
    assert updated.role_name == "new"
    assert updated.lock_version == 1


@pytest.mark.asyncio
async def test_update_rejects_stale_version(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    role = await repo.create(role_code="r", role_name="R")

    await repo.update(role.id, {"role_name": "v1"}, expected_version=0)

    with pytest.raises(ConcurrencyConflictError):
        await repo.update(role.id, {"role_name": "v2"}, expected_version=0)

    fresh = await repo.get(role.id)
    assert fresh is not None and fresh.role_name == "v1"


@pytest.mark.asyncio
async def test_update_missing_entity_raises_not_found(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    with pytest.raises(NotFoundError):
        await repo.update(999_999, {"role_name": "x"}, expected_version=0)


@pytest.mark.asyncio
async def test_update_ignores_lock_version_in_payload(db_session: AsyncSession) -> None:
    repo = RoleRepository(db_session)
    role = await repo.create(role_code="r", role_name="R")

    updated = await repo.update(
        role.id, {"role_name": "x", "lock_version": 999}, expected_version=0
    )
    assert updated.lock_version == 1
