"""Repository 层测试公共 fixture：SQLite 内存库，每张表全量建表。

测试用 SQLite（aiosqlite 驱动，已加入 dev 依赖）而非 MySQL，保证单元测试
零外部依赖、可离线运行。每个测试函数获得独立 engine / 内存库，数据完全隔离。
注意 SQLite 默认不强制外键，跨表依赖由测试显式插入父行或用任意 id 自洽。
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
