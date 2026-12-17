"""RBAC 服务：角色 / 权限 CRUD 与角色-权限全量分配（阶段 3d）。

系统预置角色（is_system=True）禁止删除与改 code，仅允许改名称/描述。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode
from app.models.auth import Permission, Role
from app.repositories.auth import (
    PermissionRepository,
    RolePermissionRepository,
    RoleRepository,
)
from app.services.audit import AuditService
from app.services.base import BaseService

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.response import PageData
    from app.schemas.auth import Principal
    from app.schemas.rbac import (
        PermissionAssign,
        PermissionCreate,
        PermissionUpdate,
        RoleCreate,
        RoleUpdate,
    )


class RoleService(BaseService["Role"]):
    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._roles = RoleRepository(session)
        self._perms = PermissionRepository(session)
        self._role_perms = RolePermissionRepository(session)
        self._audit = AuditService(session)

    async def list(
        self, *, page: int = 1, page_size: int = 20, keyword: str | None = None
    ) -> PageData[dict[str, Any]]:
        filters: list[object] | None = None
        if keyword:
            kw = f"%{keyword}%"
            filters = [or_(Role.role_code.like(kw), Role.role_name.like(kw))]
        result = await self._roles.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)

    async def get(self, role_id: int) -> Role:
        return await self._roles.get_or_404(role_id)

    async def get_by_code(self, role_code: str) -> Role | None:
        return await self._roles.get_by_role_code(role_code)

    async def create(self, payload: RoleCreate) -> Role:
        if await self._roles.get_by_role_code(payload.role_code):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"角色编码已存在: {payload.role_code}")
        await self._validate_perm_ids(payload.permission_ids)
        role = await self._roles.create(
            role_code=payload.role_code,
            role_name=payload.role_name,
            description=payload.description,
            is_system=payload.is_system,
            created_by=self._operator,
            updated_by=self._operator,
        )
        await self._replace_permissions(role.id, payload.permission_ids)
        await self._audit.record("role", role.id, "create", self._operator, after=role)
        return role

    async def update(self, role_id: int, payload: RoleUpdate) -> Role:
        role, _v = await self._roles.get_by_id_optimistic(role_id)
        values: dict[str, object] = {"updated_by": self._operator}
        if payload.role_name is not None:
            values["role_name"] = payload.role_name
        if payload.description is not None:
            values["description"] = payload.description
        updated = await self._roles.update(role_id, values, payload.lock_version)
        await self._audit.record(
            "role", role_id, "update", self._operator, before=role, after=updated
        )
        return updated

    async def soft_delete(self, role_id: int, lock_version: int) -> None:
        role, _v = await self._roles.get_by_id_optimistic(role_id)
        if role.is_system:
            raise AppError(ErrorCode.BUSINESS_ERROR, "系统预置角色禁止删除")
        await self._roles.soft_delete(role_id, lock_version)
        await self._audit.record("role", role_id, "delete", self._operator, before=role)

    async def assign_permissions(self, role_id: int, payload: PermissionAssign) -> None:
        role = await self._roles.get_or_404(role_id)
        await self._validate_perm_ids(payload.permission_ids)
        await self._replace_permissions(role_id, payload.permission_ids)
        await self._audit.record(
            "role",
            role_id,
            "assign_permissions",
            self._operator,
            before=role,
            after={"permission_ids": payload.permission_ids},
        )

    async def get_permissions(self, role_id: int) -> builtins.list[Permission]:
        await self._roles.get_or_404(role_id)
        links = await self._role_perms.list_by_role_id(role_id)
        if not links:
            return []
        result = await self._perms.list(
            filters=[Permission.id.in_([link.permission_id for link in links])],
            page_size=len(links),
        )
        return list(result.items)

    async def _validate_perm_ids(self, perm_ids: builtins.list[int]) -> None:
        if not perm_ids:
            return
        existing = await self._perms.list(
            filters=[Permission.id.in_(perm_ids)], page_size=len(perm_ids)
        )
        found = {p.id for p in existing.items}
        missing = [pid for pid in perm_ids if pid not in found]
        if missing:
            raise AppError(ErrorCode.BUSINESS_ERROR, f"权限不存在: {missing}")

    async def _replace_permissions(self, role_id: int, perm_ids: builtins.list[int]) -> None:
        for link in await self._role_perms.list_by_role_id(role_id):
            await self._role_perms.soft_delete(link.id, int(link.lock_version))
        for pid in perm_ids:
            await self._role_perms.create(
                role_id=role_id,
                permission_id=pid,
                created_by=self._operator,
                updated_by=self._operator,
            )


class PermissionService(BaseService["Permission"]):
    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._perms = PermissionRepository(session)
        self._audit = AuditService(session)

    async def list(
        self, *, page: int = 1, page_size: int = 20, keyword: str | None = None
    ) -> PageData[dict[str, Any]]:
        filters: list[object] | None = None
        if keyword:
            kw = f"%{keyword}%"
            filters = [or_(Permission.perm_code.like(kw), Permission.perm_name.like(kw))]
        result = await self._perms.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)

    async def get(self, perm_id: int) -> Permission:
        return await self._perms.get_or_404(perm_id)

    async def create(self, payload: PermissionCreate) -> Permission:
        if await self._perms.get_by_perm_code(payload.perm_code):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"权限编码已存在: {payload.perm_code}")
        perm = await self._perms.create(
            perm_code=payload.perm_code,
            perm_name=payload.perm_name,
            module=payload.module,
            created_by=self._operator,
            updated_by=self._operator,
        )
        await self._audit.record("permission", perm.id, "create", self._operator, after=perm)
        return perm

    async def update(self, perm_id: int, payload: PermissionUpdate) -> Permission:
        perm, _v = await self._perms.get_by_id_optimistic(perm_id)
        values: dict[str, object] = {"updated_by": self._operator}
        if payload.perm_name is not None:
            values["perm_name"] = payload.perm_name
        if payload.module is not None:
            values["module"] = payload.module
        updated = await self._perms.update(perm_id, values, payload.lock_version)
        await self._audit.record(
            "permission", perm_id, "update", self._operator, before=perm, after=updated
        )
        return updated

    async def soft_delete(self, perm_id: int, lock_version: int) -> None:
        perm, _v = await self._perms.get_by_id_optimistic(perm_id)
        await self._perms.soft_delete(perm_id, lock_version)
        await self._audit.record("permission", perm_id, "delete", self._operator, before=perm)
