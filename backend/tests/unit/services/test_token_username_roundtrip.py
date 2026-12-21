"""token 携带 username → Principal 解析往返（阶段 3d 确认方案 A）。"""

from __future__ import annotations

from app.api.v1.deps import get_current_user
from app.core.security import create_access_token, decode_token
from app.schemas.auth import Principal
from app.services.token_blacklist import MemoryTokenBlacklist
from fastapi.security import HTTPAuthorizationCredentials


def test_access_token_carries_username() -> None:
    token, _ = create_access_token("1", roles=["admin"], username="alice")
    payload = decode_token(token)
    assert payload["username"] == "alice"
    assert payload["sub"] == "1"
    assert payload["roles"] == ["admin"]


def test_access_token_username_defaults_empty() -> None:
    token, _ = create_access_token("1")
    assert decode_token(token)["username"] == ""


async def test_get_current_user_parses_username() -> None:
    token, _ = create_access_token("42", roles=["csr"], username="bob")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    principal = await get_current_user(creds, MemoryTokenBlacklist())
    assert isinstance(principal, Principal)
    assert principal.id == 42
    assert principal.username == "bob"
    assert principal.roles == ["csr"]
