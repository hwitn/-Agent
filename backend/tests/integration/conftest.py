"""阶段 3g 集成测试公共 fixture：独立 MySQL 测试库 + 种子基线 + 离线 API 客户端。

边界约定：
- 测试库 ``ticket_agent_test`` 与开发库 ``ticket_agent`` 物理隔离，绝不污染开发数据；
- 每个用例前置：建库（幂等）→ 建表（幂等）→ 清空全表 → 加载种子基线，保证可复现；
- 全局 dev engine 懒加载且不被触发：API 会话经 ``dependency_overrides[get_db]`` 注入测试库；
- Redis 不依赖：``get_token_blacklist`` 覆盖为内存实现；
- 本地 MySQL 不可达时，本目录所有用例自动 skip（不阻塞单元测试 / 无 DB 的 CI）。
"""

from __future__ import annotations

import asyncio
import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING

import app.models
import pytest
from app.api.v1.deps import get_db, get_token_blacklist
from app.core.config import settings
from app.core.security import create_access_token
from app.db.base import Base
from app.main import app
from app.models.auth import Role, User, UserRole
from app.models.customers import Customer, ServiceContract
from app.models.master import Product, Staff
from app.models.service_tickets import ServiceTicket
from app.seed import load_all
from app.services.token_blacklist import MemoryTokenBlacklist
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from app.services.token_blacklist import TokenBlacklist

TEST_DATABASE = "ticket_agent_test"
_db_ensured = False


def _connect_url(database: str) -> str:
    pwd = urllib.parse.quote_plus(settings.mysql_password)
    return (
        f"mysql+asyncmy://{settings.mysql_user}:{pwd}"
        f"@{settings.mysql_host}:{settings.mysql_port}/{database}"
        f"?charset={settings.mysql_charset}&allow_public_key_retrieval=true"
    )


async def _ensure_database() -> None:
    global _db_ensured
    if _db_ensured:
        return
    engine = create_async_engine(_connect_url("mysql"), pool_pre_ping=False)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{TEST_DATABASE}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
    finally:
        await engine.dispose()
    _db_ensured = True


@pytest.fixture(scope="session", autouse=True)
def _skip_without_mysql() -> None:
    """本地 MySQL 不可达则跳过整个 tests/integration 目录。"""

    async def _probe() -> None:
        engine = create_async_engine(_connect_url("mysql"), pool_pre_ping=False)
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        finally:
            await engine.dispose()

    try:
        asyncio.run(_probe())
    except (SQLAlchemyError, OSError) as exc:
        pytest.skip(f"集成测试需要本地 MySQL（{TEST_DATABASE}），当前不可达：{exc}")


@pytest.fixture
async def integration_engine() -> AsyncIterator[AsyncEngine]:
    await _ensure_database()
    engine = create_async_engine(_connect_url(TEST_DATABASE), pool_pre_ping=True, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


async def _reset_and_seed(session: AsyncSession) -> None:
    await session.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    for table in Base.metadata.sorted_tables:
        await session.execute(text(f"TRUNCATE TABLE `{table.name}`"))
    await session.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    await session.commit()
    await load_all(session)
    await session.commit()


@pytest.fixture
async def db_session(integration_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(
        integration_engine,
        expire_on_commit=False,
        class_=AsyncSession,
        autoflush=False,
    )
    session = factory()
    try:
        await _reset_and_seed(session)
        yield session
    finally:
        await session.close()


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


@pytest.fixture
async def auth_headers(db_session: AsyncSession) -> Callable[[str], dict[str, str]]:
    """按用户名签发合法 Bearer token（角色从种子库实时读取，端到端验证鉴权）。"""

    async def _make(username: str) -> dict[str, str]:
        user = await db_session.scalar(select(User).where(User.username == username))
        assert user is not None, f"种子用户不存在: {username}"
        rows = await db_session.execute(
            select(Role.role_code)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
        )
        roles = [role for (role,) in rows.all()]
        token, _ = create_access_token(str(user.id), roles, user.username)
        return {"Authorization": f"Bearer {token}"}

    return _make


@dataclass
class SeedRefs:
    customer_id: int
    product_id: int
    contract_id: int
    fe_wang_staff_id: int
    fe_zhao_staff_id: int
    demo_ticket_id: int
    demo_ticket_lock_version: int


@pytest.fixture
async def seed_refs(db_session: AsyncSession) -> SeedRefs:
    customer = await db_session.scalar(select(Customer).where(Customer.customer_no == "CU20250001"))
    product = await db_session.scalar(select(Product).where(Product.product_code == "PRD-ACX1"))
    contract = await db_session.scalar(
        select(ServiceContract).where(ServiceContract.contract_no == "CT2025-0001")
    )
    fe_wang = await db_session.scalar(
        select(Staff).join(User, User.id == Staff.user_id).where(User.username == "fe_wang")
    )
    fe_zhao = await db_session.scalar(
        select(Staff).join(User, User.id == Staff.user_id).where(User.username == "fe_zhao")
    )
    demo_ticket = await db_session.scalar(
        select(ServiceTicket).where(ServiceTicket.ticket_no == "TKT-DEMO-0001")
    )
    assert customer is not None
    assert product is not None
    assert contract is not None
    assert fe_wang is not None
    assert fe_zhao is not None
    assert demo_ticket is not None
    return SeedRefs(
        customer_id=customer.id,
        product_id=product.id,
        contract_id=contract.id,
        fe_wang_staff_id=fe_wang.id,
        fe_zhao_staff_id=fe_zhao.id,
        demo_ticket_id=demo_ticket.id,
        demo_ticket_lock_version=demo_ticket.lock_version,
    )
