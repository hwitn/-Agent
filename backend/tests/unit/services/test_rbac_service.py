"""RoleService / PermissionService 测试：CRUD / 权限分配 / 系统角色保护。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError, NotFoundError
from app.schemas.auth import Principal
from app.schemas.rbac import (
    PermissionAssign,
    PermissionCreate,
    PermissionUpdate,
    RoleCreate,
    RoleUpdate,
)
from app.services.rbac import PermissionService, RoleService


def _role_svc(db_session) -> RoleService:
    return RoleService(db_session, Principal(id=1, username="admin"))


def _perm_svc(db_session) -> PermissionService:
    return PermissionService(db_session, Principal(id=1, username="admin"))


@pytest.mark.anyio
async def test_create_role_with_permissions(db_session) -> None:
    perm = await _perm_svc(db_session).create(
        PermissionCreate(perm_code="ticket:create", perm_name="创建工单")
    )
    role = await _role_svc(db_session).create(
        RoleCreate(role_code="csr", role_name="客服", permission_ids=[perm.id])
    )
    assert role.role_code == "csr"
    perms = await _role_svc(db_session).get_permissions(role.id)
    assert [p.perm_code for p in perms] == ["ticket:create"]


@pytest.mark.anyio
async def test_create_duplicate_role_code_fails(db_session) -> None:
    svc = _role_svc(db_session)
    await svc.create(RoleCreate(role_code="ra", role_name="ra"))
    with pytest.raises(AppError, match="角色编码已存在"):
        await svc.create(RoleCreate(role_code="ra", role_name="ra2"))


@pytest.mark.anyio
async def test_update_role_name(db_session) -> None:
    svc = _role_svc(db_session)
    role = await svc.create(RoleCreate(role_code="mgr", role_name="经理"))
    updated = await svc.update(
        role.id, RoleUpdate(lock_version=role.lock_version, role_name="主管")
    )
    assert updated.role_name == "主管"
    assert updated.role_code == "mgr"


@pytest.mark.anyio
async def test_system_role_cannot_be_deleted(db_session) -> None:
    svc = _role_svc(db_session)
    role = await svc.create(RoleCreate(role_code="sys", role_name="sys", is_system=True))
    with pytest.raises(AppError, match="系统预置角色禁止删除"):
        await svc.soft_delete(role.id, role.lock_version)


@pytest.mark.anyio
async def test_role_soft_delete(db_session) -> None:
    svc = _role_svc(db_session)
    role = await svc.create(RoleCreate(role_code="tmp", role_name="tmp"))
    await svc.soft_delete(role.id, role.lock_version)
    with pytest.raises(NotFoundError):
        await svc.get(role.id)


@pytest.mark.anyio
async def test_assign_permissions_full_replace(db_session) -> None:
    p1 = await _perm_svc(db_session).create(PermissionCreate(perm_code="p1", perm_name="p1"))
    p2 = await _perm_svc(db_session).create(PermissionCreate(perm_code="p2", perm_name="p2"))
    svc = _role_svc(db_session)
    role = await svc.create(RoleCreate(role_code="xr", role_name="xr", permission_ids=[p1.id]))
    await svc.assign_permissions(role.id, PermissionAssign(permission_ids=[p2.id]))
    perms = await svc.get_permissions(role.id)
    assert [p.perm_code for p in perms] == ["p2"]


@pytest.mark.anyio
async def test_permission_crud(db_session) -> None:
    svc = _perm_svc(db_session)
    perm = await svc.create(
        PermissionCreate(perm_code="ticket:read", perm_name="查看", module="ticket")
    )
    assert perm.module == "ticket"

    updated = await svc.update(
        perm.id, PermissionUpdate(lock_version=perm.lock_version, module="tickets")
    )
    assert updated.module == "tickets"

    with pytest.raises(AppError, match="权限编码已存在"):
        await svc.create(PermissionCreate(perm_code="ticket:read", perm_name="dup"))
