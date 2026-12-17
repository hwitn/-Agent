"""安全工具：密码哈希、JWT 双 token 签发与解析（见 ADR-0005）。

- access token 短时效，携带身份与角色声明；
- refresh token 长时效，仅用于刷新；
- 每个 token 含 jti，用于 Redis 黑名单吊销。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import bcrypt
import jwt

from app.core.config import settings

if TYPE_CHECKING:
    from typing import Any
from app.core.exceptions import AppError, ErrorCode


def utcnow() -> datetime:
    """统一 UTC 当前时间（微秒精度），全项目时间读写只走此函数。"""
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: str, roles: list[str] | None = None, username: str = ""
) -> tuple[str, str]:
    """返回 (token, jti)。``username`` 一并写入 claim，供审计字段直接落库。"""
    jti = _new_jti()
    expire = utcnow() + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    payload = {
        "sub": str(subject),
        "username": username,
        "roles": roles or [],
        "jti": jti,
        "type": "access",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm), jti


def create_refresh_token(subject: str) -> tuple[str, str]:
    """返回 (token, jti)。"""
    jti = _new_jti()
    expire = utcnow() + timedelta(days=settings.jwt_refresh_token_expire_days)
    payload = {
        "sub": str(subject),
        "jti": jti,
        "type": "refresh",
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm), jti


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as err:
        raise AppError(ErrorCode.TOKEN_EXPIRED, "token 已过期", http_status=401) from err
    except jwt.InvalidTokenError as err:
        raise AppError(ErrorCode.TOKEN_INVALID, "token 无效", http_status=401) from err


def _new_jti() -> str:
    import uuid

    return uuid.uuid4().hex
