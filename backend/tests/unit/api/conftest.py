"""API 层测试公共 fixture：SQLite 内存库 + 依赖覆盖（get_db / token 黑名单）。

与 services 层一致：零外部依赖、每用例独立内存库。通过 ``dependency_overrides``
把真实 MySQL 会话与 Redis 黑名单替换为内存实现，使端点可在无外部服务下测试。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import app.models
import pytest
from app.api.v1.deps import get_db, get_token_blacklist
from app.db.base import Base
from app.main import app
from app.services.token_blacklist import MemoryTokenBlacklist
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.services.token_blacklist import TokenBlacklist


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession, autoflush=False
    )
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def token_blacklist() -> MemoryTokenBlacklist:
    return MemoryTokenBlacklist()


@pytest.fixture
async def client(
    db_session: AsyncSession, token_blacklist: TokenBlacklist
) -> AsyncIterator[AsyncClient]:
    async def _override_db() -> AsyncIterator[AsyncSession]:
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    async def _override_blacklist() -> AsyncIterator[TokenBlacklist]:
        yield token_blacklist

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_token_blacklist] = _override_blacklist
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
