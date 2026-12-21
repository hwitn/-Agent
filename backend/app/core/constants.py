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


__all__ = ["RoleCode"]
