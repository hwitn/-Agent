"""API 依赖注入：DB 会话、当前用户、角色校验、幂等键（见 ADR-0005 / 开发指导 6.2）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.db.session import get_db
from app.schemas.auth import Principal

if TYPE_CHECKING:
    from collections.abc import Callable

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal:
    """从 Bearer token 解析当前用户。模型/用户表在阶段 1 建模前先返回声明主体。"""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise UnauthorizedError("token 类型错误")
    sub = payload.get("sub")
    if not sub:
        raise UnauthorizedError("token 缺少主体声明")
    return Principal(
        id=int(sub),
        username=str(payload.get("username", "")),
        roles=list(payload.get("roles", [])),
    )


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


__all__ = ["get_current_user", "get_db", "get_idempotency_key", "require_roles"]
