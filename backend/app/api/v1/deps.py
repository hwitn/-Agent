"""API 依赖注入：DB 会话、当前用户、角色校验、幂等键（见 ADR-0005 / 开发指导 6.2）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import ForbiddenError, TokenRevokedError, UnauthorizedError
from app.core.redis import get_redis
from app.core.security import decode_token
from app.db.session import get_db
from app.schemas.auth import Principal
from app.services.token_blacklist import RedisTokenBlacklist, TokenBlacklist

if TYPE_CHECKING:
    from collections.abc import Callable

    from redis.asyncio import Redis

bearer_scheme = HTTPBearer(auto_error=False)


async def get_token_blacklist(redis: Redis = Depends(get_redis)) -> TokenBlacklist:
    """注入 token 黑名单实现。

    生产路径走 Redis；单元测试通过 ``app.dependency_overrides`` 替换为
    :class:`MemoryTokenBlacklist`，避免依赖真实 Redis（见阶段 3e）。
    """
    return RedisTokenBlacklist(redis)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    blacklist: TokenBlacklist = Depends(get_token_blacklist),
) -> Principal:
    """从 Bearer access token 解析当前用户，并校验 jti 未被吊销。

    登出 / 刷新轮换后 jti 会被写入黑名单，此后同一 token 立即失效
    （:class:`TokenRevokedError` → 40102）。
    """
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise UnauthorizedError("token 类型错误")
    jti = payload.get("jti")
    if jti and await blacklist.revoked(str(jti)):
        raise TokenRevokedError()
    sub = payload.get("sub")
    if not sub:
        raise UnauthorizedError("token 缺少主体声明")
    return Principal(
        id=int(sub),
        username=str(payload.get("username", "")),
        roles=list(payload.get("roles", [])),
    )


def get_raw_access_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """提取原始 access token 字符串（登出时据此取 jti 加入黑名单）。"""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    return credentials.credentials


def require_roles(*allowed_roles: str) -> Callable[..., Principal]:
    """角色校验依赖工厂：传入允许的角色编码，命中其一即通过。"""

    def _checker(principal: Principal = Depends(get_current_user)) -> Principal:
        if not allowed_roles:
            return principal
        if not (set(principal.roles) & set(allowed_roles)):
            raise ForbiddenError()
        return principal

    return _checker


def get_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str | None:
    """提取幂等键，Service 层据此做重复请求去重（见《开发指导》6.2）。"""
    return idempotency_key


__all__ = [
    "get_current_user",
    "get_db",
    "get_idempotency_key",
    "get_raw_access_token",
    "get_token_blacklist",
    "require_roles",
]
