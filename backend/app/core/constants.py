"""全局常量：角色编码、权限码（与 3h 种子数据对齐，禁止散落硬编码）。

角色编码采用 snake_case，与《数据库设计文档》11.1 ``roles.role_code`` 举例
（``service_desk`` / ``field_engineer``）保持一致；种子数据（阶段 3h）须按此
清单导入，``require_roles`` 端点门控统一引用本模块常量。
"""

from __future__ import annotations


class RoleCode:
    """系统内置 6 类角色编码。"""

    SERVICE_DESK = "service_desk"
    FIELD_ENGINEER = "field_engineer"
    TECH_LEAD = "tech_lead"
    ADMIN = "admin"
    QUALITY = "quality"
    AGENT = "agent"


class PermCode:
    """系统预置权限码（与 3h 种子数据一致，供后续细粒度权限门控引用）。

    当前 13 个工具端点在 API 层以角色（``require_roles``）门控；权限码为
    RBAC 基线数据，角色-权限关联矩阵与各端点允许角色一一对应，便于审计
    与未来切换到 ``require_perms``。新增工具须在此补常量并同步种子。
    """

    CUSTOMER_IDENTIFY = "customer:identify"
    REQUEST_CREATE = "request:create"
    REQUEST_CLASSIFY = "request:classify"
    KNOWLEDGE_SEARCH = "knowledge:search"
    TICKET_CREATE = "ticket:create"
    TICKET_ASSIGN = "ticket:assign"
    ACTION_RECORD = "action:record"
    TICKET_ESCALATE = "ticket:escalate"
    TICKET_CONFIRM = "ticket:confirm"
    TICKET_REOPEN = "ticket:reopen"
    TICKET_CLOSE = "ticket:close"
    TICKET_CHECK_SLA = "ticket:check_sla"
    TICKET_RECOMMEND = "ticket:recommend"


__all__ = ["PermCode", "RoleCode"]
