"""鉴权端点：登录 / 刷新令牌 / 登出（见 ADR-0005 / 阶段 3e）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends

from app.api.v1.deps import (
    get_current_user,
    get_db,
    get_raw_access_token,
    get_token_blacklist,
)
from app.core.logging import get_trace_id
from app.core.response import ApiResponse, success
from app.schemas.auth import LoginRequest, Principal, RefreshRequest, TokenPair
from app.services.auth import AuthService

if TYPE_CHECKING:
    from typing import Any

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.services.token_blacklist import TokenBlacklist

router = APIRouter()


def _anonymous_principal() -> Principal:
    """登录/刷新时尚未完成认证，构造一个空主体供 Service 审计落库回退。"""
    return Principal(id=0, username="")


@router.post(
    "/login",
    response_model=ApiResponse[TokenPair],
    summary="账号密码登录",
    description="校验用户名与密码，签发 access + refresh 双令牌。",
)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_db),
    blacklist: TokenBlacklist = Depends(get_token_blacklist),
) -> dict[str, Any]:
    tokens = await AuthService(session, _anonymous_principal(), blacklist).login(
        body.username, body.password
    )
    return success(tokens.model_dump(), trace_id=get_trace_id())


@router.post(
    "/refresh",
    response_model=ApiResponse[TokenPair],
    summary="刷新令牌",
    description="用未过期的 refresh token 换取新的双令牌；旧 refresh 立即吊销。",
)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_db),
    blacklist: TokenBlacklist = Depends(get_token_blacklist),
) -> dict[str, Any]:
    tokens = await AuthService(session, _anonymous_principal(), blacklist).refresh(
        body.refresh_token
    )
    return success(tokens.model_dump(), trace_id=get_trace_id())


@router.post(
    "/logout",
    summary="登出",
    description="吊销当前 access token 的 jti，该 token 此后立即失效。",
)
async def logout(
    raw_token: str = Depends(get_raw_access_token),
    principal: Principal = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    blacklist: TokenBlacklist = Depends(get_token_blacklist),
) -> dict[str, Any]:
    await AuthService(session, principal, blacklist).logout(raw_token)
    return success(trace_id=get_trace_id())
