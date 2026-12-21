"""阶段 3g：种子基线在真实 MySQL 测试库上的可复现性验证。

与 ``tests/unit/seed/test_seed.py`` 互补：单元测试在 SQLite 内存库验证加载器逻辑，
本测试在 MySQL 8 上验证 DDL / 数据类型 / 事务行为与生产一致，并断言基线可重复加载
不产生重复数据。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from app.models.assignments import TicketAssignment
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.customers import Customer, ServiceContract, SlaPolicy
from app.models.external_mappings import ExternalIdMapping
from app.models.knowledge import KnowledgeArticle
from app.models.master import Product, Staff
from app.models.service_requests import ServiceRequest
from app.models.service_tickets import ServiceTicket
from app.seed import load_all
from sqlalchemy import func, select

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

EXPECTED = {
    "roles": 6,
    "permissions": 13,
    "role_permissions": 54,
    "users": 8,
    "user_roles": 8,
    "staff": 4,
    "products": 3,
    "customers": 3,
    "sla_policies": 6,
    "contracts": 4,
    "knowledge_articles": 4,
    "external_mappings": 2,
    "demo_requests": 1,
    "demo_tickets": 1,
    "demo_assignments": 1,
}

_MODELS = (
    Role,
    Permission,
    RolePermission,
    User,
    UserRole,
    Staff,
    Product,
    Customer,
    SlaPolicy,
    ServiceContract,
    KnowledgeArticle,
    ExternalIdMapping,
    ServiceRequest,
    ServiceTicket,
    TicketAssignment,
)


def _key(model: type) -> str:
    return {
        Role: "roles",
        Permission: "permissions",
        RolePermission: "role_permissions",
        User: "users",
        UserRole: "user_roles",
        Staff: "staff",
        Product: "products",
        Customer: "customers",
        SlaPolicy: "sla_policies",
        ServiceContract: "contracts",
        KnowledgeArticle: "knowledge_articles",
        ExternalIdMapping: "external_mappings",
        ServiceRequest: "demo_requests",
        ServiceTicket: "demo_tickets",
        TicketAssignment: "demo_assignments",
    }[model]


async def _count(session: AsyncSession, model: type) -> int:
    result = await session.execute(select(func.count()).select_from(model))
    return int(result.scalar_one())


@pytest.mark.asyncio
async def test_seed_baseline_row_counts_on_mysql(db_session: AsyncSession) -> None:
    """db_session fixture 已在测试库加载一次种子，断言实际行数 == 基线。"""
    for model in _MODELS:
        assert await _count(db_session, model) == EXPECTED[_key(model)], model.__name__


@pytest.mark.asyncio
async def test_seed_reload_is_idempotent_on_mysql(db_session: AsyncSession) -> None:
    """在已含基线数据的测试库上再次 load_all，零新建、行数不变。"""
    before = {model: await _count(db_session, model) for model in _MODELS}

    summary = await load_all(db_session)
    await db_session.flush()

    assert sum(summary.created.values()) == 0
    assert summary.as_dict()["created"] == {}
    for model in _MODELS:
        assert await _count(db_session, model) == before[model], model.__name__
