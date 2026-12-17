"""Redis 异步客户端单例（见 ADR-0005：jti 黑名单 / 缓存 / 分布式锁）。

单进程内复用一个连接池；依赖注入 ``get_redis`` 供 Service/中间件获取。
单元测试默认使用 ``MemoryTokenBlacklist`` 不连 Redis，仅生产路径走此处。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.config import settings
from app.core.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from redis.asyncio import Redis

logger = get_logger(__name__)

_redis: Redis | None = None


def create_redis() -> Redis:
    """惰性创建并返回单例 Redis 客户端（decode_responses=True，直接取 str）。"""
    global _redis
    if _redis is None:
        from redis.asyncio import from_url

        _redis = from_url(settings.redis_url, decode_responses=True)
        logger.info("redis.client_created", url=_safe_url(settings.redis_url))
    return _redis


def _safe_url(url: str) -> str:
    """日志脱敏：隐藏密码。"""
    if "@" not in url:
        return url
    scheme, rest = url.split("://", 1)
    creds, host = rest.rsplit("@", 1)
    if ":" in creds:
        user = creds.split(":", 1)[0]
        creds = f"{user}:***"
    return f"{scheme}://{creds}@{host}"


async def get_redis() -> AsyncIterator[Redis]:
    """FastAPI 依赖：注入当前进程的 Redis 客户端。"""
    yield create_redis()


async def close_redis() -> None:
    """应用关闭时释放连接池（在 lifespan shutdown 调用）。"""
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None
        logger.info("redis.client_closed")
