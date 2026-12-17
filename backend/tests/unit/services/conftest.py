"""Service 层测试公共 fixture：SQLite 内存库，每张表全量建表。

与 repositories 层保持一致：零外部依赖、每用例独立内存库。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import app.models  # noqa: F401  注册全部 23 张模型到 Base.metadata
import pytest
from app.db.base import Base
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session

    await engine.dispose()
