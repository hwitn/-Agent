"""阶段 3h 种子数据测试：幂等性 + 基线计数 + 角色-权限矩阵。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from app.core.constants import RoleCode
from app.core.security import verify_password
from app.models.assignments import TicketAssignment
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.customers import Customer, ServiceContract, SlaPolicy
from app.models.external_mappings import ExternalIdMapping
from app.models.knowledge import KnowledgeArticle
from app.models.master import Product, Staff
from app.models.service_requests import ServiceRequest
from app.models.service_tickets import ServiceTicket
from app.seed import data, load_all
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


async def _count(session: AsyncSession, model: type) -> int:
    result = await session.execute(select(func.count()).select_from(model))
    return int(result.scalar_one())


@pytest.mark.asyncio
async def test_seed_loads_baseline(db_session: AsyncSession) -> None:
    summary = await load_all(db_session)
    await db_session.flush()

    assert summary.as_dict()["created"] == {k: v for k, v in EXPECTED.items()}
    for key, value in EXPECTED.items():
        assert getattr(summary, key) == value, key

    # 数据库实际行数与基线一致
    assert await _count(db_session, Role) == EXPECTED["roles"]
    assert await _count(db_session, Permission) == EXPECTED["permissions"]
    assert await _count(db_session, RolePermission) == EXPECTED["role_permissions"]
    assert await _count(db_session, User) == EXPECTED["users"]
    assert await _count(db_session, UserRole) == EXPECTED["user_roles"]
    assert await _count(db_session, Staff) == EXPECTED["staff"]
    assert await _count(db_session, Product) == EXPECTED["products"]
    assert await _count(db_session, Customer) == EXPECTED["customers"]
    assert await _count(db_session, SlaPolicy) == EXPECTED["sla_policies"]
    assert await _count(db_session, ServiceContract) == EXPECTED["contracts"]
    assert await _count(db_session, KnowledgeArticle) == EXPECTED["knowledge_articles"]
    assert await _count(db_session, ExternalIdMapping) == EXPECTED["external_mappings"]
    assert await _count(db_session, ServiceRequest) == EXPECTED["demo_requests"]
    assert await _count(db_session, ServiceTicket) == EXPECTED["demo_tickets"]
    assert await _count(db_session, TicketAssignment) == EXPECTED["demo_assignments"]


@pytest.mark.asyncio
async def test_seed_is_idempotent(db_session: AsyncSession) -> None:
    first = await load_all(db_session)
    await db_session.flush()
    second = await load_all(db_session)
    await db_session.flush()

    # 第二次运行零新建
    assert sum(second.created.values()) == 0
    assert second.as_dict()["created"] == {}

    # 总行数与首次完全一致，无重复
    for model in (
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
    ):
        before = await _count(db_session, model)
        assert before == getattr(first, _summary_key(model)), model.__name__


def _summary_key(model: type) -> str:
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


@pytest.mark.asyncio
async def test_role_permission_matrix_matches_data(db_session: AsyncSession) -> None:
    await load_all(db_session)
    await db_session.flush()

    for role_code, expected_perms in data.ROLE_PERMISSIONS.items():
        role = await db_session.scalar(select(Role).where(Role.role_code == role_code))
        assert role is not None, role_code
        result = await db_session.execute(
            select(Permission.perm_code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role.id)
            .order_by(Permission.perm_code)
        )
        actual = sorted(row[0] for row in result.all())
        assert actual == sorted(expected_perms), role_code

    # admin 拥有全部 13 个权限
    admin = await db_session.scalar(select(Role).where(Role.role_code == RoleCode.ADMIN))
    assert admin is not None
    admin_perm_count = await db_session.scalar(
        select(func.count()).select_from(RolePermission).where(RolePermission.role_id == admin.id)
    )
    assert admin_perm_count == EXPECTED["permissions"]


@pytest.mark.asyncio
async def test_demo_ticket_has_current_assignment(db_session: AsyncSession) -> None:
    await load_all(db_session)
    await db_session.flush()

    ticket = await db_session.scalar(
        select(ServiceTicket).where(ServiceTicket.ticket_no == "TKT-DEMO-0001")
    )
    assert ticket is not None
    assert ticket.ticket_status == "ASSIGNED"
    assert ticket.assigned_staff_id is not None

    current = await db_session.scalar(
        select(TicketAssignment).where(
            TicketAssignment.ticket_id == ticket.id,
            TicketAssignment.is_current.is_(True),
        )
    )
    assert current is not None
    assert current.assignment_status == "ACCEPTED"
    assert current.to_staff_id == ticket.assigned_staff_id


@pytest.mark.asyncio
async def test_seed_default_password_is_usable(db_session: AsyncSession) -> None:
    await load_all(db_session)
    await db_session.flush()

    admin = await db_session.scalar(select(User).where(User.username == "admin"))
    assert admin is not None
    assert verify_password("Seed@123456", admin.password_hash)
    assert not verify_password("wrong-password", admin.password_hash)


@pytest.mark.asyncio
async def test_seed_respects_env_password(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SEED_USER_PASSWORD", "EnvPass@2025")
    await load_all(db_session)
    await db_session.flush()

    admin = await db_session.scalar(select(User).where(User.username == "admin"))
    assert admin is not None
    assert verify_password("EnvPass@2025", admin.password_hash)
    assert not verify_password("Seed@123456", admin.password_hash)
