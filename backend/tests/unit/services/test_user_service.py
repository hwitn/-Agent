"""UserService 测试：CRUD / 角色分配 / 重置密码 / 乐观锁 / 审计触发。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError, ConcurrencyConflictError, NotFoundError
from app.models.enums import UserStatus
from app.repositories.audit import AuditLogRepository
from app.repositories.auth import UserRepository, UserRoleRepository
from app.schemas.auth import Principal
from app.schemas.users import PasswordReset, RoleAssign, UserCreate, UserUpdate
from app.services.rbac import RoleService
from app.services.users import UserService


def _svc(db_session) -> UserService:
    return UserService(db_session, Principal(id=1, username="admin"))


async def _make_role(db_session, code: str = "csr") -> int:
    from app.schemas.rbac import RoleCreate

    role = await RoleService(db_session, Principal(id=1, username="admin")).create(
        RoleCreate(role_code=code, role_name=code)
    )
    return role.id


@pytest.mark.anyio
async def test_create_user_hashes_password_and_assigns_roles(db_session) -> None:
    role_id = await _make_role(db_session)
    user = await _svc(db_session).create(
        UserCreate(username="bob", password="secret123", role_ids=[role_id])
    )
    assert user.id is not None
    assert user.username == "bob"
    assert user.password_hash != "secret123"
    assert user.created_by == "admin"

    links = await UserRoleRepository(db_session).list_by_user_id(user.id)
    assert len(links) == 1 and links[0].role_id == role_id

    logs = await AuditLogRepository(db_session).list_by_entity("user", user.id)
    assert logs[0].action == "create" and logs[0].operator == "admin"


@pytest.mark.anyio
async def test_create_duplicate_username_fails(db_session) -> None:
    await _svc(db_session).create(UserCreate(username="dup", password="secret123"))
    with pytest.raises(AppError, match="用户名已存在"):
        await _svc(db_session).create(UserCreate(username="dup", password="secret123"))


@pytest.mark.anyio
async def test_create_with_invalid_role_fails(db_session) -> None:
    with pytest.raises(AppError, match="角色不存在"):
        await _svc(db_session).create(
            UserCreate(username="xyz", password="secret123", role_ids=[999])
        )


@pytest.mark.anyio
async def test_get_user_404(db_session) -> None:
    with pytest.raises(NotFoundError):
        await _svc(db_session).get(999)


@pytest.mark.anyio
async def test_list_with_keyword(db_session) -> None:
    svc = _svc(db_session)
    await svc.create(UserCreate(username="alice", password="secret123", display_name="Alice"))
    await svc.create(UserCreate(username="bob", password="secret123", display_name="Robert"))
    page = await svc.list(keyword="ali")
    assert page.total == 1
    assert page.items[0]["username"] == "alice"


@pytest.mark.anyio
async def test_update_with_correct_version(db_session) -> None:
    svc = _svc(db_session)
    user = await svc.create(UserCreate(username="carol", password="secret123"))
    old_version = int(user.lock_version)
    updated = await svc.update(
        user.id, UserUpdate(lock_version=old_version, display_name="Carol X")
    )
    assert updated.display_name == "Carol X"
    assert updated.lock_version == old_version + 1


@pytest.mark.anyio
async def test_update_stale_version_conflicts(db_session) -> None:
    svc = _svc(db_session)
    user = await svc.create(UserCreate(username="dave", password="secret123"))
    stale = int(user.lock_version)
    await svc.update(user.id, UserUpdate(lock_version=stale, display_name="D"))
    with pytest.raises(ConcurrencyConflictError):
        await svc.update(user.id, UserUpdate(lock_version=stale, display_name="D2"))


@pytest.mark.anyio
async def test_soft_delete_excludes_from_list(db_session) -> None:
    svc = _svc(db_session)
    user = await svc.create(UserCreate(username="eve", password="secret123"))
    await svc.soft_delete(user.id, user.lock_version)
    with pytest.raises(NotFoundError):
        await svc.get(user.id)
    page = await svc.list()
    assert page.total == 0


@pytest.mark.anyio
async def test_assign_roles_full_replace(db_session) -> None:
    role_a = await _make_role(db_session, "ra")
    role_b = await _make_role(db_session, "rb")
    svc = _svc(db_session)
    user = await svc.create(UserCreate(username="frank", password="secret123", role_ids=[role_a]))
    await svc.assign_roles(user.id, RoleAssign(role_ids=[role_b]))
    links = await UserRoleRepository(db_session).list_by_user_id(user.id)
    assert [link.role_id for link in links] == [role_b]


@pytest.mark.anyio
async def test_reset_password_changes_hash(db_session) -> None:
    from app.core.security import verify_password

    svc = _svc(db_session)
    user = await svc.create(UserCreate(username="grace", password="oldpass"))
    await svc.reset_password(user.id, PasswordReset(new_password="newpass456"))
    refreshed = await UserRepository(db_session).get(user.id, include_deleted=True)
    assert refreshed is not None
    assert verify_password("newpass456", refreshed.password_hash) is True
    assert verify_password("oldpass", refreshed.password_hash) is False
    assert refreshed.user_status == UserStatus.ACTIVE.value
