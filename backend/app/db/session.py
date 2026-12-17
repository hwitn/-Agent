"""数据库连接与会话管理（见 ADR-0002）。

异步 engine（asyncmy）+ async_sessionmaker；连接池预热 ping。
业务层通过 get_db 依赖获取会话，一个用例一个事务。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

logger = get_logger(__name__)

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=settings.app_debug,
    future=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：每个请求一个会话、一个事务；成功统一提交，异常自动回滚。

    事务边界（策略 B）：Service 层只做 flush（Repository 已封装），不碰
    commit/rollback；一个请求内跨多个 Repository 的写操作天然同事务。
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def ping_db() -> bool:
    """健康检查用：探测数据库连通性，失败返回 False 而非抛异常。"""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.warning("db.ping_failed", error=str(exc))
        return False
    except Exception as exc:
        logger.warning("db.ping_unexpected", error=str(exc))
        return False
