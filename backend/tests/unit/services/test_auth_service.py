"""AuthService 测试：登录/登出/刷新，覆盖鉴权、乐观锁更新、审计触发。"""

from __future__ import annotations

import pytest
from app.core.exceptions import AppError, ErrorCode, TokenRevokedError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
)
from app.models.enums import UserStatus
from app.repositories.audit import AuditLogRepository
from app.repositories.auth import RoleRepository, UserRepository, UserRoleRepository
from app.schemas.auth import Principal, TokenPair
from app.services.auth import AuthService


async def _make_user(
    db_session,
    username: str = "alice",
    password: str = "pwd123",
    status: str = UserStatus.ACTIVE.value,
):
    return await UserRepository(db_session).create(
        username=username,
        password_hash=hash_password(password),
        user_status=status,
        created_by="system",
    )


async def _make_role(db_session, code: str = "admin"):
    return await RoleRepository(db_session).create(
        role_code=code, role_name=code, created_by="system"
    )


async def _assign(db_session, user_id: int, role_id: int):
    return await UserRoleRepository(db_session).create(
        user_id=user_id, role_id=role_id, created_by="system"
    )


def _svc(db_session, principal: Principal | None = None) -> AuthService:
    return AuthService(db_session, principal or Principal(id=0, username=""))


@pytest.mark.anyio
async def test_login_success_returns_tokens_and_audits(db_session) -> None:
    user = await _make_user(db_session)
    role = await _make_role(db_session)
    await _assign(db_session, user.id, role.id)

    result = await _svc(db_session).login("alice", "pwd123")
    assert isinstance(result, TokenPair)
    assert result.access_token and result.refresh_token
    assert result.expires_in > 0

    payload = decode_token(result.access_token)
    assert payload["sub"] == str(user.id)
    assert payload["username"] == "alice"
    assert payload["roles"] == ["admin"]

    logs = await AuditLogRepository(db_session).list_by_entity("user", user.id)
    assert [log.action for log in logs] == ["login"]
    assert logs[0].operator == "alice"


@pytest.mark.anyio
async def test_login_updates_last_login_at(db_session) -> None:
    user = await _make_user(db_session)
    assert user.last_login_at is None
    await _svc(db_session).login("alice", "pwd123")
    refreshed = await UserRepository(db_session).get(user.id)
    assert refreshed is not None and refreshed.last_login_at is not None


@pytest.mark.anyio
async def test_login_wrong_password(db_session) -> None:
    await _make_user(db_session)
    with pytest.raises(UnauthorizedError):
        await _svc(db_session).login("alice", "wrong")


@pytest.mark.anyio
async def test_login_user_not_found_does_not_leak(db_session) -> None:
    with pytest.raises(UnauthorizedError, match="用户名或密码错误"):
        await _svc(db_session).login("ghost", "pwd123")


@pytest.mark.anyio
async def test_login_disabled_account(db_session) -> None:
    await _make_user(db_session, status=UserStatus.DISABLED.value)
    with pytest.raises(UnauthorizedError, match="已被禁用"):
        await _svc(db_session).login("alice", "pwd123")


@pytest.mark.anyio
async def test_logout_revokes_access_token(db_session) -> None:
    user = await _make_user(db_session)
    access_token, jti = create_access_token(str(user.id), username="alice")
    svc = AuthService(db_session, Principal(id=user.id, username="alice"))
    await svc.logout(access_token)
    assert await svc._blacklist.revoked(jti) is True


@pytest.mark.anyio
async def test_logout_is_idempotent(db_session) -> None:
    user = await _make_user(db_session)
    access_token, _ = create_access_token(str(user.id), username="alice")
    svc = AuthService(db_session, Principal(id=user.id, username="alice"))
    await svc.logout(access_token)
    await svc.logout(access_token)


@pytest.mark.anyio
async def test_refresh_rotates_and_revokes_old(db_session) -> None:
    user = await _make_user(db_session)
    refresh_token, old_jti = create_refresh_token(str(user.id))
    svc = _svc(db_session)

    result = await svc.refresh(refresh_token)
    assert result.refresh_token != refresh_token
    assert await svc._blacklist.revoked(old_jti) is True

    payload = decode_token(result.access_token)
    assert payload["sub"] == str(user.id)
    assert payload["username"] == "alice"


@pytest.mark.anyio
async def test_refresh_rejects_revoked_token(db_session) -> None:
    user = await _make_user(db_session)
    refresh_token, _ = create_refresh_token(str(user.id))
    svc = _svc(db_session)
    await svc.refresh(refresh_token)
    with pytest.raises(TokenRevokedError):
        await svc.refresh(refresh_token)


@pytest.mark.anyio
async def test_refresh_rejects_access_token(db_session) -> None:
    user = await _make_user(db_session)
    access_token, _ = create_access_token(str(user.id), username="alice")
    with pytest.raises(AppError) as exc_info:
        await _svc(db_session).refresh(access_token)
    assert exc_info.value.code == ErrorCode.TOKEN_INVALID
