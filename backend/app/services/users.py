"""用户管理服务：CRUD + 角色全量分配 + 重置密码（阶段 3d）。

角色分配为全量替换：先软删除该用户现有 user_roles，再创建新的关联。
所有写操作走乐观锁 + 审计一行。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode
from app.core.security import hash_password
from app.models.auth import Role, User
from app.repositories.auth import RoleRepository, UserRepository, UserRoleRepository
from app.services.audit import AuditService
from app.services.base import BaseService

if TYPE_CHECKING:
    import builtins

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.response import PageData
    from app.schemas.auth import Principal
    from app.schemas.users import PasswordReset, RoleAssign, UserCreate, UserUpdate


class UserService(BaseService["User"]):
    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._users = UserRepository(session)
        self._roles = RoleRepository(session)
        self._user_roles = UserRoleRepository(session)
        self._audit = AuditService(session)

    async def list(
        self, *, page: int = 1, page_size: int = 20, keyword: str | None = None
    ) -> PageData[dict[str, Any]]:
        filters: list[object] | None = None
        if keyword:
            kw = f"%{keyword}%"
            filters = [or_(User.username.like(kw), User.display_name.like(kw))]
        result = await self._users.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)

    async def get(self, user_id: int) -> User:
        return await self._users.get_or_404(user_id)

    async def create(self, payload: UserCreate) -> User:
        if await self._users.get_by_username(payload.username):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"用户名已存在: {payload.username}")
        if payload.email and await self._users.get_by_email(payload.email):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"邮箱已被使用: {payload.email}")
        await self._validate_role_ids(payload.role_ids)

        user = await self._users.create(
            username=payload.username,
            password_hash=hash_password(payload.password),
            display_name=payload.display_name,
            email=payload.email,
            phone=payload.phone,
            customer_id=payload.customer_id,
            created_by=self._operator,
            updated_by=self._operator,
        )
        await self._replace_roles(user.id, payload.role_ids)
        await self._audit.record("user", user.id, "create", self._operator, after=user)
        return user

    async def update(self, user_id: int, payload: UserUpdate) -> User:
        user, _version = await self._users.get_by_id_optimistic(user_id)
        values: dict[str, object] = {"updated_by": self._operator}
        for field in ("display_name", "email", "phone", "user_status", "customer_id"):
            val = getattr(payload, field)
            if val is not None:
                values[field] = val
        updated = await self._users.update(user_id, values, payload.lock_version)
        await self._audit.record(
            "user", user_id, "update", self._operator, before=user, after=updated
        )
        return updated

    async def soft_delete(self, user_id: int, lock_version: int) -> None:
        user, _version = await self._users.get_by_id_optimistic(user_id)
        await self._users.soft_delete(user_id, lock_version)
        await self._audit.record("user", user_id, "delete", self._operator, before=user)

    async def assign_roles(self, user_id: int, payload: RoleAssign) -> None:
        await self._users.get_or_404(user_id)
        await self._validate_role_ids(payload.role_ids)
        user = await self._users.get(user_id)
        await self._replace_roles(user_id, payload.role_ids)
        await self._audit.record(
            "user",
            user_id,
            "assign_roles",
            self._operator,
            before=user,
            after={"role_ids": payload.role_ids},
        )

    async def reset_password(self, user_id: int, payload: PasswordReset) -> None:
        user, version = await self._users.get_by_id_optimistic(user_id)
        await self._users.update(
            user_id,
            {"password_hash": hash_password(payload.new_password), "updated_by": self._operator},
            version,
        )
        await self._audit.record(
            "user",
            user_id,
            "reset_password",
            self._operator,
            before=user,
            after={"password_hash": "***"},
        )

    async def _validate_role_ids(self, role_ids: builtins.list[int]) -> None:
        if not role_ids:
            return
        existing = await self._roles.list(filters=[Role.id.in_(role_ids)], page_size=len(role_ids))
        found = {r.id for r in existing.items}
        missing = [rid for rid in role_ids if rid not in found]
        if missing:
            raise AppError(ErrorCode.BUSINESS_ERROR, f"角色不存在: {missing}")

    async def _replace_roles(self, user_id: int, role_ids: builtins.list[int]) -> None:
        for link in await self._user_roles.list_by_user_id(user_id):
            await self._user_roles.soft_delete(link.id, int(link.lock_version))
        for rid in role_ids:
            await self._user_roles.create(
                user_id=user_id,
                role_id=rid,
                created_by=self._operator,
                updated_by=self._operator,
            )
