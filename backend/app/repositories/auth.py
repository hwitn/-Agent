"""权限与用户域 Repository（RBAC 三表 + 登录账号 + 用户角色关联）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.repositories.base import BaseRepository


class RoleRepository(BaseRepository[Role]):
    model = Role

    async def get_by_role_code(self, role_code: str) -> Role | None:
        stmt = select(Role).where(Role.role_code == role_code).where(Role.is_deleted.is_(False))
        return await self.session.scalar(stmt)


class PermissionRepository(BaseRepository[Permission]):
    model = Permission

    async def get_by_perm_code(self, perm_code: str) -> Permission | None:
        stmt = (
            select(Permission)
            .where(Permission.perm_code == perm_code)
            .where(Permission.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)


class RolePermissionRepository(BaseRepository[RolePermission]):
    model = RolePermission

    async def list_by_role_id(self, role_id: int) -> list[RolePermission]:
        stmt = (
            select(RolePermission)
            .where(RolePermission.role_id == role_id)
            .where(RolePermission.is_deleted.is_(False))
        )
        return list((await self.session.execute(stmt)).scalars().all())


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_username(self, username: str) -> User | None:
        stmt = select(User).where(User.username == username).where(User.is_deleted.is_(False))
        return await self.session.scalar(stmt)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email).where(User.is_deleted.is_(False))
        return await self.session.scalar(stmt)


class UserRoleRepository(BaseRepository[UserRole]):
    model = UserRole

    async def list_by_user_id(self, user_id: int) -> list[UserRole]:
        stmt = (
            select(UserRole)
            .where(UserRole.user_id == user_id)
            .where(UserRole.is_deleted.is_(False))
        )
        return list((await self.session.execute(stmt)).scalars().all())
