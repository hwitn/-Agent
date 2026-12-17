"""鉴权服务：登录 / 登出 / 刷新（阶段 3d 首个业务 Service，立骨架样板）。

骨架约定（适用于后续所有业务 Service）：
- 构造注入 ``session + principal``，内部 new 本域 Repository + AuditService，
  共用同一 session 与事务（由 ``get_db`` 统一提交/回滚）；
- 方法签名只带业务参数，operator 取自 ``self._operator``（principal.username
  空则回退 ``"system"``）；登录场景 operator 取被登录账号的 username；
- 写操作末尾显式调 ``AuditService.record`` 一行（混合审计方案）；
- 更新走 Repository 乐观锁：``get_by_id_optimistic`` 取 version → ``update``。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.exceptions import AppError, ErrorCode, TokenRevokedError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    utcnow,
    verify_password,
)
from app.models.auth import Role
from app.models.enums import UserStatus
from app.repositories.auth import RoleRepository, UserRepository, UserRoleRepository
from app.schemas.auth import Principal, TokenPair
from app.services.audit import AuditService
from app.services.base import BaseService
from app.services.token_blacklist import MemoryTokenBlacklist, TokenBlacklist

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.auth import User  # noqa: F401  供 BaseService["User"] 前向引用解析


def _ttl_from_exp(exp: int | None) -> int:
    """根据 token 的 exp 计算剩余秒数（下限 0，避免负 TTL）。"""
    if not exp:
        return 0
    return max(exp - int(utcnow().timestamp()), 0)


class AuthService(BaseService["User"]):
    """登录鉴权域服务。"""

    def __init__(
        self,
        session: AsyncSession,
        principal: Principal,
        blacklist: TokenBlacklist | None = None,
    ) -> None:
        super().__init__(session, principal)
        self._blacklist: TokenBlacklist = blacklist or MemoryTokenBlacklist()
        self._users = UserRepository(session)
        self._user_roles = UserRoleRepository(session)
        self._roles = RoleRepository(session)
        self._audit = AuditService(session)

    async def _load_role_codes(self, user_id: int) -> list[str]:
        links = await self._user_roles.list_by_user_id(user_id)
        if not links:
            return []
        page = await self._roles.list(
            filters=[Role.id.in_([link.role_id for link in links])],
            page_size=len(links),
        )
        return [role.role_code for role in page.items]

    async def login(self, username: str, password: str) -> TokenPair:
        """账号密码登录，返回双 token；失败统一不区分账号是否存在（防枚举）。"""
        user = await self._users.get_by_username(username)
        if user is None or not verify_password(password, user.password_hash):
            raise UnauthorizedError("用户名或密码错误")
        if user.user_status != UserStatus.ACTIVE.value:
            raise UnauthorizedError("账号已被禁用，请联系管理员")

        role_codes = await self._load_role_codes(user.id)
        access_token, _ = create_access_token(
            str(user.id), roles=role_codes, username=user.username
        )
        refresh_token, _ = create_refresh_token(str(user.id))

        now = utcnow()
        _entity, version = await self._users.get_by_id_optimistic(user.id)
        updated = await self._users.update(
            user.id, {"last_login_at": now, "updated_by": user.username}, version
        )
        await self._audit.record(
            "user", user.id, "login", user.username, before=user, after=updated
        )
        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=_access_expires_in_seconds(),
        )

    async def logout(self, access_token: str) -> None:
        """登出：将 access token 的 jti 加入黑名单直至其自然过期；幂等。"""
        payload = decode_token(access_token)
        jti = str(payload.get("jti", ""))
        if not jti:
            return
        if await self._blacklist.revoked(jti):
            return
        await self._blacklist.add(jti, _ttl_from_exp(payload.get("exp")))
        await self._audit.record("user", int(payload["sub"]), "logout", self._operator)

    async def refresh(self, refresh_token: str) -> TokenPair:
        """刷新：校验 refresh token 未吊销，签发新双 token 并轮换旧 refresh。"""
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise AppError(ErrorCode.TOKEN_INVALID, "token 类型错误", http_status=401)
        jti = str(payload.get("jti", ""))
        if not jti or await self._blacklist.revoked(jti):
            raise TokenRevokedError()

        user_id = int(payload["sub"])
        user = await self._users.get_or_404(user_id)
        if user.user_status != UserStatus.ACTIVE.value:
            raise UnauthorizedError("账号已被禁用，请联系管理员")

        await self._blacklist.add(jti, _ttl_from_exp(payload.get("exp")))
        role_codes = await self._load_role_codes(user_id)
        access_token, _ = create_access_token(
            str(user_id), roles=role_codes, username=user.username
        )
        new_refresh, _ = create_refresh_token(str(user_id))
        await self._audit.record("user", user_id, "refresh", user.username)
        return TokenPair(
            access_token=access_token,
            refresh_token=new_refresh,
            expires_in=_access_expires_in_seconds(),
        )


def _access_expires_in_seconds() -> int:
    from app.core.config import settings

    return settings.jwt_access_token_expire_minutes * 60
