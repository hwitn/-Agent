"""鉴权端点 API 测试：登录 / 刷新 / 登出 / 吊销端到端，覆盖统一响应与错误码。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from app.core.security import decode_token, hash_password
from app.models.enums import UserStatus
from app.repositories.auth import RoleRepository, UserRepository, UserRoleRepository

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


async def _seed_user(
    db_session: AsyncSession,
    username: str = "alice",
    password: str = "pwd123",
    role_code: str = "admin",
    status: str = UserStatus.ACTIVE.value,
) -> None:
    user = await UserRepository(db_session).create(
        username=username,
        password_hash=hash_password(password),
        user_status=status,
        created_by="system",
    )
    role = await RoleRepository(db_session).create(
        role_code=role_code, role_name=role_code, created_by="system"
    )
    await UserRoleRepository(db_session).create(
        user_id=user.id, role_id=role.id, created_by="system"
    )


async def _login(client: AsyncClient, username: str = "alice", password: str = "pwd123"):
    resp = await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    return resp


@pytest.mark.anyio
async def test_login_success_returns_token_pair(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_user(db_session)

    resp = await _login(client)

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["message"] == "success"
    assert body["data"]["token_type"] == "bearer"
    assert body["data"]["access_token"]
    assert body["data"]["refresh_token"]
    assert body["data"]["expires_in"] > 0

    payload = decode_token(body["data"]["access_token"])
    assert payload["username"] == "alice"
    assert payload["roles"] == ["admin"]


@pytest.mark.anyio
async def test_login_wrong_password_returns_401(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_user(db_session)

    resp = await _login(client, password="wrong")

    assert resp.status_code == 401
    assert resp.json()["code"] == 20001


@pytest.mark.anyio
async def test_login_user_not_found_does_not_leak(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_user(db_session)

    resp = await _login(client, username="ghost")

    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == 20001
    assert body["message"] == "用户名或密码错误"


@pytest.mark.anyio
async def test_logout_then_reuse_token_is_revoked(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_user(db_session)
    token = (await _login(client)).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    first = await client.post("/api/v1/auth/logout", headers=headers)
    assert first.status_code == 200
    assert first.json()["code"] == 0

    second = await client.post("/api/v1/auth/logout", headers=headers)
    assert second.status_code == 401
    assert second.json()["code"] == 20005


@pytest.mark.anyio
async def test_protected_endpoint_without_token_returns_401(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/logout")
    assert resp.status_code == 401
    assert resp.json()["code"] == 20001


@pytest.mark.anyio
async def test_refresh_rotates_and_revokes_old(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_user(db_session)
    old_refresh = (await _login(client)).json()["data"]["refresh_token"]

    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["refresh_token"] != old_refresh
    assert data["access_token"]

    reused = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert reused.status_code == 401
    assert reused.json()["code"] == 20005


@pytest.mark.anyio
async def test_refresh_rejects_access_token(client: AsyncClient, db_session: AsyncSession) -> None:
    await _seed_user(db_session)
    access_token = (await _login(client)).json()["data"]["access_token"]

    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": access_token})
    assert resp.status_code == 401
    assert resp.json()["code"] == 20003
