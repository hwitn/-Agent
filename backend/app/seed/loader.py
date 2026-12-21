"""幂等种子加载器（阶段 3h）。

按业务键先查后插（get-or-create），可重复运行：已存在的记录跳过，
关联表（role_permissions / user_roles）确保存在即可，不删除既有额外关联，
避免覆盖运维侧手动调整。适用于 MySQL 开发/测试库与 SQLite 单元库。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import DeclarativeBase

from app.core.security import hash_password, utcnow
from app.models.assignments import TicketAssignment
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.customers import Customer, ServiceContract, SlaPolicy
from app.models.external_mappings import ExternalIdMapping
from app.models.knowledge import KnowledgeArticle
from app.models.master import Product, Staff
from app.models.service_requests import ServiceRequest
from app.models.service_tickets import ServiceTicket
from app.seed import data

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

M = TypeVar("M", bound=DeclarativeBase)

CREATED_BY = "seed"
DEFAULT_PASSWORD = "Seed@123456"


@dataclass
class SeedSummary:
    """种子加载结果统计。"""

    roles: int = 0
    permissions: int = 0
    role_permissions: int = 0
    users: int = 0
    user_roles: int = 0
    staff: int = 0
    products: int = 0
    customers: int = 0
    sla_policies: int = 0
    contracts: int = 0
    knowledge_articles: int = 0
    external_mappings: int = 0
    demo_requests: int = 0
    demo_tickets: int = 0
    demo_assignments: int = 0
    created: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "roles": self.roles,
            "permissions": self.permissions,
            "role_permissions": self.role_permissions,
            "users": self.users,
            "user_roles": self.user_roles,
            "staff": self.staff,
            "products": self.products,
            "customers": self.customers,
            "sla_policies": self.sla_policies,
            "contracts": self.contracts,
            "knowledge_articles": self.knowledge_articles,
            "external_mappings": self.external_mappings,
            "demo_requests": self.demo_requests,
            "demo_tickets": self.demo_tickets,
            "demo_assignments": self.demo_assignments,
            "created": dict(self.created),
        }


def _seed_audit() -> dict[str, str]:
    return {"created_by": CREATED_BY, "updated_by": CREATED_BY}


def _bump(summary: SeedSummary, key: str) -> None:
    setattr(summary, key, getattr(summary, key) + 1)
    summary.created[key] = summary.created.get(key, 0) + 1


async def _ensure(
    session: AsyncSession,
    model: type[M],
    key: str,
    value: Any,
    defaults: dict[str, Any],
) -> tuple[M, bool]:
    """按业务键 get-or-create；返回 (实例, 是否新建)。"""
    stmt = select(model).where(getattr(model, key) == value)
    existing = await session.scalar(stmt)
    if existing is not None:
        return existing, False
    obj = model(**{key: value}, **defaults)
    session.add(obj)
    await session.flush()
    return obj, True


async def _ensure_composite(
    session: AsyncSession,
    model: type[M],
    filters: dict[str, Any],
    defaults: dict[str, Any],
) -> tuple[M, bool]:
    stmt = select(model)
    for col, val in filters.items():
        stmt = stmt.where(getattr(model, col) == val)
    existing = await session.scalar(stmt)
    if existing is not None:
        return existing, False
    obj = model(**filters, **defaults)
    session.add(obj)
    await session.flush()
    return obj, True


async def load_all(session: AsyncSession) -> SeedSummary:
    """加载全部种子数据（幂等）。"""
    summary = SeedSummary()

    password_hash = hash_password(os.environ.get("SEED_USER_PASSWORD", DEFAULT_PASSWORD))

    # 1. 角色
    role_by_code: dict[str, int] = {}
    for r in data.ROLES:
        role, created = await _ensure(
            session,
            Role,
            "role_code",
            r["role_code"],
            {
                "role_name": r["role_name"],
                "description": r["description"],
                "is_system": r["is_system"],
                **_seed_audit(),
            },
        )
        role_by_code[r["role_code"]] = int(role.id)
        if created:
            _bump(summary, "roles")

    # 2. 权限
    perm_by_code: dict[str, int] = {}
    for p in data.PERMISSIONS:
        perm, created = await _ensure(
            session,
            Permission,
            "perm_code",
            p["perm_code"],
            {
                "perm_name": p["perm_name"],
                "module": p["module"],
                **_seed_audit(),
            },
        )
        perm_by_code[p["perm_code"]] = int(perm.id)
        if created:
            _bump(summary, "permissions")

    # 3. 角色-权限关联
    for role_code, perm_codes in data.ROLE_PERMISSIONS.items():
        role_id = role_by_code.get(role_code)
        if role_id is None:
            continue
        for pc in perm_codes:
            perm_id = perm_by_code.get(pc)
            if perm_id is None:
                continue
            _, created = await _ensure_composite(
                session,
                RolePermission,
                {"role_id": role_id, "permission_id": perm_id},
                _seed_audit(),
            )
            if created:
                _bump(summary, "role_permissions")

    # 4. 用户
    user_by_username: dict[str, int] = {}
    for u in data.USERS:
        username = u["username"]
        user, created = await _ensure(
            session,
            User,
            "username",
            username,
            {
                "password_hash": password_hash,
                "display_name": u["display_name"],
                "email": u["email"],
                "phone": u["phone"],
                **_seed_audit(),
            },
        )
        user_by_username[username] = int(user.id)
        if created:
            _bump(summary, "users")

    # 5. 用户-角色关联
    for u in data.USERS:
        user_id = user_by_username.get(u["username"])
        if user_id is None:
            continue
        for rc in u["roles"]:
            role_id = role_by_code.get(rc)
            if role_id is None:
                continue
            _, created = await _ensure_composite(
                session, UserRole, {"user_id": user_id, "role_id": role_id}, _seed_audit()
            )
            if created:
                _bump(summary, "user_roles")

    # 6. 技能档案 staff（仅 USERS 中带 staff 子项者，1—1 关联 user）
    for u in data.USERS:
        staff_spec = u.get("staff")
        if staff_spec is None:
            continue
        user_id = user_by_username.get(u["username"])
        if user_id is None:
            continue
        _, created = await _ensure(
            session,
            Staff,
            "user_id",
            user_id,
            {
                "staff_no": staff_spec["staff_no"],
                "real_name": staff_spec["real_name"],
                "team": staff_spec["team"],
                "region": staff_spec["region"],
                "skills": staff_spec["skills"],
                "current_load": staff_spec.get("current_load", 0),
                **_seed_audit(),
            },
        )
        if created:
            _bump(summary, "staff")

    # 7. 产品
    product_by_code: dict[str, int] = {}
    for prod in data.PRODUCTS:
        product, created = await _ensure(
            session,
            Product,
            "product_code",
            prod["product_code"],
            {
                "product_name": prod["product_name"],
                "model": prod["model"],
                "version": prod["version"],
                "product_status": prod["product_status"],
                **_seed_audit(),
            },
        )
        product_by_code[prod["product_code"]] = int(product.id)
        if created:
            _bump(summary, "products")

    # 回填 staff.product_ids（依赖产品 id 解析结果，建档案时无法写入）
    for u in data.USERS:
        staff_spec = u.get("staff")
        if staff_spec is None:
            continue
        uid = user_by_username.get(u["username"])
        if uid is None:
            continue
        staff: Staff | None = await session.scalar(select(Staff).where(Staff.user_id == uid))
        if staff is None:
            continue
        pids = [product_by_code[pc] for pc in staff_spec["product_codes"] if pc in product_by_code]
        if staff.product_ids != pids:
            staff.product_ids = pids
            staff.updated_by = CREATED_BY

    # 8. 客户
    customer_by_no: dict[str, int] = {}
    for c in data.CUSTOMERS:
        customer, created = await _ensure(
            session,
            Customer,
            "customer_no",
            c["customer_no"],
            {
                "customer_name": c["customer_name"],
                "customer_type": c["customer_type"],
                "contact_name": c["contact_name"],
                "contact_phone": c["contact_phone"],
                "contact_email": c["contact_email"],
                "region": c["region"],
                "address": c["address"],
                "industry": c["industry"],
                "is_verified": c["is_verified"],
                **_seed_audit(),
            },
        )
        customer_by_no[c["customer_no"]] = int(customer.id)
        if created:
            _bump(summary, "customers")

    # 9. SLA 策略
    sla_by_code: dict[str, int] = {}
    for s in data.SLA_POLICIES:
        policy, created = await _ensure(
            session,
            SlaPolicy,
            "policy_code",
            s["policy_code"],
            {
                "policy_name": s["policy_name"],
                "contract_level": s["contract_level"],
                "ticket_priority": s["ticket_priority"],
                "first_response_minutes": s["first_response_minutes"],
                "resolution_minutes": s["resolution_minutes"],
                **_seed_audit(),
            },
        )
        sla_by_code[s["policy_code"]] = int(policy.id)
        if created:
            _bump(summary, "sla_policies")

    # 10. 服务合同
    contract_by_no: dict[str, int] = {}
    for ct in data.CONTRACTS:
        contract, created = await _ensure(
            session,
            ServiceContract,
            "contract_no",
            ct["contract_no"],
            {
                "customer_id": customer_by_no.get(ct["customer_no"]),
                "product_id": product_by_code.get(ct["product_code"]),
                "contract_level": ct["contract_level"],
                "contract_status": ct["contract_status"],
                "sla_policy_id": sla_by_code.get(ct["policy_code"]),
                "coverage_scope": ct["coverage_scope"],
                "max_tickets": ct["max_tickets"],
                "start_date": date.fromisoformat(ct["start_date"]),
                "end_date": date.fromisoformat(ct["end_date"]),
                **_seed_audit(),
            },
        )
        contract_by_no[ct["contract_no"]] = int(contract.id)
        if created:
            _bump(summary, "contracts")

    # 11. 知识文章
    for ka in data.KNOWLEDGE_ARTICLES:
        _, created = await _ensure(
            session,
            KnowledgeArticle,
            "article_code",
            ka["article_code"],
            {
                "title": ka["title"],
                "knowledge_type": ka["knowledge_type"],
                "knowledge_status": ka["knowledge_status"],
                "product_id": product_by_code.get(ka["product_code"]),
                "applicable_contract_levels": ka["applicable_levels"],
                "version": ka["version"],
                "content": ka["content"],
                "summary": ka["summary"],
                "keywords": ka["keywords"],
                **_seed_audit(),
            },
        )
        if created:
            _bump(summary, "knowledge_articles")

    # 12. 外部 ID 映射
    for em in data.EXTERNAL_MAPPINGS:
        internal_id = customer_by_no.get(em["customer_no"])
        if internal_id is None:
            continue
        _, created = await _ensure_composite(
            session,
            ExternalIdMapping,
            {
                "external_source": em["external_source"],
                "external_type": em["external_type"],
                "external_id": em["external_id"],
            },
            {
                "internal_type": em["internal_type"],
                "internal_id": internal_id,
                "mapping_meta": em["mapping_meta"],
                "last_synced_at": utcnow(),
                **_seed_audit(),
            },
        )
        if created:
            _bump(summary, "external_mappings")

    # 13. 演示报障请求
    for rq in data.DEMO_REQUESTS:
        _, created = await _ensure(
            session,
            ServiceRequest,
            "request_no",
            rq["request_no"],
            {
                "customer_id": customer_by_no.get(rq["customer_no"]),
                "product_id": product_by_code.get(rq["product_code"]),
                "contract_id": contract_by_no.get(rq["contract_no"]),
                "channel": rq["channel"],
                "contact_name": rq["contact_name"],
                "contact_phone": rq["contact_phone"],
                "symptom": rq["symptom"],
                "priority": rq["priority"],
                **_seed_audit(),
            },
        )
        if created:
            _bump(summary, "demo_requests")

    # 14. 演示工单 + 派单
    staff_by_username: dict[str, int] = {}
    for u in data.USERS:
        if u.get("staff") is None:
            continue
        uid = user_by_username.get(u["username"])
        if uid is None:
            continue
        s = await session.scalar(select(Staff).where(Staff.user_id == uid))
        if s is not None:
            staff_by_username[u["username"]] = int(s.id)

    for tk in data.DEMO_TICKETS:
        ticket, created = await _ensure(
            session,
            ServiceTicket,
            "ticket_no",
            tk["ticket_no"],
            {
                "title": tk["title"],
                "description": tk["description"],
                "customer_id": customer_by_no.get(tk["customer_no"]),
                "product_id": product_by_code.get(tk["product_code"]),
                "contract_id": contract_by_no.get(tk["contract_no"]),
                "sla_policy_id": sla_by_code.get("SLA-PREMIUM-HIGH"),
                "category": tk["category"],
                "ticket_priority": tk["ticket_priority"],
                "ticket_status": tk["ticket_status"],
                "assigned_staff_id": staff_by_username.get(tk["assigned_staff_username"]),
                "need_confirmation": tk["need_confirmation"],
                "sla_due_at": utcnow(),
                **_seed_audit(),
            },
        )
        if created:
            _bump(summary, "demo_tickets")

        # 15. 演示派单（幂等：若该工单已存在当前派单则跳过）
        existing_current = await session.scalar(
            select(TicketAssignment).where(
                TicketAssignment.ticket_id == int(ticket.id),
                TicketAssignment.is_current.is_(True),
            )
        )
        if existing_current is None:
            to_staff_id = staff_by_username.get(tk["assigned_staff_username"])
            if to_staff_id is not None:
                assignment = TicketAssignment(
                    ticket_id=int(ticket.id),
                    to_staff_id=to_staff_id,
                    assigned_by=tk["assigned_staff_username"],
                    assignment_status="ACCEPTED",
                    reason=next(
                        (
                            a["reason"]
                            for a in data.DEMO_ASSIGNMENTS
                            if a["ticket_no"] == tk["ticket_no"]
                        ),
                        "",
                    ),
                    accepted_at=utcnow(),
                    is_current=True,
                    created_by=CREATED_BY,
                )
                session.add(assignment)
                await session.flush()
                _bump(summary, "demo_assignments")

    await session.flush()
    return summary
