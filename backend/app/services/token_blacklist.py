"""Token 黑名单（jti 吊销）：登出与刷新轮换后使旧 token 失效。

抽象为协议 ``TokenBlacklist``，两种实现：
- ``MemoryTokenBlacklist``：进程内 dict，dev/单元测试零外部依赖；
- ``RedisTokenBlacklist``：生产用，SET 带 TTL，天然过期清理、跨进程共享。

Service 层通过构造注入 ``TokenBlacklist``，默认走内存实现；FastAPI 依赖
在生产路径注入 ``RedisTokenBlacklist``（见 ``get_token_blacklist``）。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from redis.asyncio import Redis

_REVOKED_PREFIX = "jti:revoked:"


@runtime_checkable
class TokenBlacklist(Protocol):
    """jti 黑名单契约：写入带 TTL，查询返回是否仍在吊销期内。"""

    async def add(self, jti: str, ttl_seconds: int) -> None:
        """将 jti 加入黑名单，``ttl_seconds`` 后自动失效（应 <= token 剩余有效期）。"""

    async def revoked(self, jti: str) -> bool:
        """jti 是否在吊销期内（已过期视为未吊销）。"""


class MemoryTokenBlacklist:
    """进程内实现：单测与单机 dev 用。"""

    def __init__(self) -> None:
        self._store: dict[str, float] = {}

    async def add(self, jti: str, ttl_seconds: int) -> None:
        self._store[jti] = time.time() + max(ttl_seconds, 0)

    async def revoked(self, jti: str) -> bool:
        exp = self._store.get(jti)
        if exp is None:
            return False
        if exp < time.time():
            self._store.pop(jti, None)
            return False
        return True


class RedisTokenBlacklist:
    """生产实现：Redis SETEX，key 带前缀避免冲突。"""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def add(self, jti: str, ttl_seconds: int) -> None:
        await self._redis.setex(_REVOKED_PREFIX + jti, max(ttl_seconds, 1), "1")

    async def revoked(self, jti: str) -> bool:
        return bool(await self._redis.exists(_REVOKED_PREFIX + jti))
