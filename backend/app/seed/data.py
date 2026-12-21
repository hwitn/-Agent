"""种子数据定义（阶段 3h）。

所有业务键（``role_code`` / ``perm_code`` / ``username`` / ``staff_no`` /
``product_code`` / ``customer_no`` / ``policy_code`` / ``contract_no`` /
``article_code`` / ``request_no`` / ``ticket_no``）保证唯一；loader 按业务键
先查后插，脚本可重复运行不报错、不产生重复数据。

角色-权限关联矩阵与 13 个工具端点的 ``require_roles`` 门控一一对应
（``admin`` 额外授予全部权限），便于审计与未来切换到 ``require_perms``。
"""

from __future__ import annotations

from typing import Any, NotRequired, TypedDict

from app.core.constants import PermCode, RoleCode
from app.models.enums import (
    ContractLevel,
    ContractStatus,
    CustomerType,
    KnowledgeStatus,
    KnowledgeType,
    ProductStatus,
    TicketPriority,
    TicketStatus,
)


class RoleSeed(TypedDict):
    role_code: str
    role_name: str
    description: str
    is_system: bool


class PermissionSeed(TypedDict):
    perm_code: str
    perm_name: str
    module: str


class StaffSeed(TypedDict):
    staff_no: str
    real_name: str
    team: str | None
    region: str | None
    skills: list[str]
    product_codes: list[str]
    current_load: NotRequired[int]


class UserSeed(TypedDict):
    username: str
    display_name: str
    email: str | None
    phone: str | None
    roles: list[str]
    staff: NotRequired[StaffSeed]


class ProductSeed(TypedDict):
    product_code: str
    product_name: str
    model: str | None
    version: str
    product_status: str


class CustomerSeed(TypedDict):
    customer_no: str
    customer_name: str
    customer_type: str
    contact_name: str | None
    contact_phone: str | None
    contact_email: str | None
    region: str | None
    address: str | None
    industry: str | None
    is_verified: bool


class SlaPolicySeed(TypedDict):
    policy_code: str
    policy_name: str
    contract_level: str
    ticket_priority: str
    first_response_minutes: int
    resolution_minutes: int


class ContractSeed(TypedDict):
    contract_no: str
    customer_no: str
    product_code: str
    contract_level: str
    contract_status: str
    policy_code: str
    coverage_scope: dict[str, Any] | None
    max_tickets: int
    start_date: str
    end_date: str


class KnowledgeSeed(TypedDict):
    article_code: str
    title: str
    knowledge_type: str
    knowledge_status: str
    product_code: str
    applicable_levels: list[str]
    version: str
    content: str | None
    summary: str | None
    keywords: list[str]


class ExternalMappingSeed(TypedDict):
    customer_no: str
    internal_type: str
    external_source: str
    external_type: str
    external_id: str
    mapping_meta: dict[str, Any] | None


class DemoRequestSeed(TypedDict):
    request_no: str
    customer_no: str
    product_code: str
    contract_no: str
    channel: str
    contact_name: str | None
    contact_phone: str | None
    symptom: str
    priority: str | None


class DemoTicketSeed(TypedDict):
    ticket_no: str
    title: str
    description: str | None
    customer_no: str
    product_code: str
    contract_no: str
    category: str
    ticket_priority: str
    ticket_status: str
    assigned_staff_username: str
    need_confirmation: bool


class DemoAssignmentSeed(TypedDict):
    ticket_no: str
    to_staff_username: str
    assigned_by: str
    reason: str | None
    assignment_status: str
    is_current: bool


# ---- 角色（6 类系统内置，is_system=True）----
ROLES: list[RoleSeed] = [
    {
        "role_code": RoleCode.ADMIN,
        "role_name": "系统管理员",
        "description": "全量权限，系统预置",
        "is_system": True,
    },
    {
        "role_code": RoleCode.SERVICE_DESK,
        "role_name": "服务台",
        "description": "客户报障受理、派单、工单流转",
        "is_system": True,
    },
    {
        "role_code": RoleCode.FIELD_ENGINEER,
        "role_name": "现场工程师",
        "description": "现场服务、动作登记",
        "is_system": True,
    },
    {
        "role_code": RoleCode.TECH_LEAD,
        "role_name": "技术主管",
        "description": "疑难工单处理、升级审批",
        "is_system": True,
    },
    {
        "role_code": RoleCode.QUALITY,
        "role_name": "质检",
        "description": "SLA 监控、服务质量检查",
        "is_system": True,
    },
    {
        "role_code": RoleCode.AGENT,
        "role_name": "智能体",
        "description": "Agent 编排工具调用身份",
        "is_system": True,
    },
]

# ---- 权限点（13 个工具对齐）----
PERMISSIONS: list[PermissionSeed] = [
    {"perm_code": PermCode.CUSTOMER_IDENTIFY, "perm_name": "客户识别", "module": "customer"},
    {"perm_code": PermCode.REQUEST_CREATE, "perm_name": "报障入库", "module": "request"},
    {"perm_code": PermCode.REQUEST_CLASSIFY, "perm_name": "服务请求分类", "module": "request"},
    {"perm_code": PermCode.KNOWLEDGE_SEARCH, "perm_name": "知识检索", "module": "knowledge"},
    {"perm_code": PermCode.TICKET_CREATE, "perm_name": "创建工单", "module": "ticket"},
    {"perm_code": PermCode.TICKET_ASSIGN, "perm_name": "派单", "module": "ticket"},
    {"perm_code": PermCode.ACTION_RECORD, "perm_name": "记录服务动作", "module": "action"},
    {"perm_code": PermCode.TICKET_ESCALATE, "perm_name": "升级工单", "module": "ticket"},
    {"perm_code": PermCode.TICKET_CONFIRM, "perm_name": "请求客户确认", "module": "ticket"},
    {"perm_code": PermCode.TICKET_REOPEN, "perm_name": "重开工单", "module": "ticket"},
    {"perm_code": PermCode.TICKET_CLOSE, "perm_name": "关闭工单", "module": "ticket"},
    {"perm_code": PermCode.TICKET_CHECK_SLA, "perm_name": "查询 SLA 时限", "module": "ticket"},
    {"perm_code": PermCode.TICKET_RECOMMEND, "perm_name": "推荐处理人", "module": "ticket"},
]

# 角色 -> 权限码矩阵（与端点 require_roles 门控对齐；admin 额外全量）
ALL_PERM_CODES: list[str] = [p["perm_code"] for p in PERMISSIONS]
ROLE_PERMISSIONS: dict[str, list[str]] = {
    RoleCode.ADMIN: list(ALL_PERM_CODES),
    RoleCode.SERVICE_DESK: [
        PermCode.CUSTOMER_IDENTIFY,
        PermCode.REQUEST_CREATE,
        PermCode.REQUEST_CLASSIFY,
        PermCode.KNOWLEDGE_SEARCH,
        PermCode.TICKET_CREATE,
        PermCode.TICKET_ASSIGN,
        PermCode.ACTION_RECORD,
        PermCode.TICKET_ESCALATE,
        PermCode.TICKET_CONFIRM,
        PermCode.TICKET_REOPEN,
        PermCode.TICKET_CLOSE,
        PermCode.TICKET_CHECK_SLA,
        PermCode.TICKET_RECOMMEND,
    ],
    RoleCode.AGENT: [
        PermCode.CUSTOMER_IDENTIFY,
        PermCode.REQUEST_CREATE,
        PermCode.REQUEST_CLASSIFY,
        PermCode.KNOWLEDGE_SEARCH,
        PermCode.TICKET_CREATE,
        PermCode.TICKET_ASSIGN,
        PermCode.TICKET_ESCALATE,
        PermCode.TICKET_CONFIRM,
        PermCode.TICKET_REOPEN,
        PermCode.TICKET_CLOSE,
        PermCode.TICKET_CHECK_SLA,
        PermCode.TICKET_RECOMMEND,
    ],
    RoleCode.TECH_LEAD: [
        PermCode.REQUEST_CLASSIFY,
        PermCode.KNOWLEDGE_SEARCH,
        PermCode.TICKET_CREATE,
        PermCode.TICKET_ASSIGN,
        PermCode.TICKET_ESCALATE,
        PermCode.TICKET_REOPEN,
        PermCode.TICKET_CLOSE,
        PermCode.TICKET_CHECK_SLA,
        PermCode.TICKET_RECOMMEND,
    ],
    RoleCode.FIELD_ENGINEER: [
        PermCode.KNOWLEDGE_SEARCH,
        PermCode.ACTION_RECORD,
        PermCode.TICKET_ESCALATE,
        PermCode.TICKET_CONFIRM,
    ],
    RoleCode.QUALITY: [
        PermCode.CUSTOMER_IDENTIFY,
        PermCode.KNOWLEDGE_SEARCH,
        PermCode.TICKET_CHECK_SLA,
    ],
}

# ---- 用户（密码来自环境变量 SEED_USER_PASSWORD，默认 Seed@123456）----
USERS: list[UserSeed] = [
    {
        "username": "admin",
        "display_name": "系统管理员",
        "email": "admin@ticket-agent.local",
        "phone": "13000000000",
        "roles": [RoleCode.ADMIN],
    },
    {
        "username": "sd_zhang",
        "display_name": "张服务台",
        "email": "sd_zhang@ticket-agent.local",
        "phone": "13800001001",
        "roles": [RoleCode.SERVICE_DESK],
        "staff": {
            "staff_no": "ST-SD-001",
            "real_name": "张服务台",
            "team": "服务台一组",
            "region": "华东",
            "skills": ["受理", "派单"],
            "product_codes": ["PRD-ACX1", "PRD-ACX2", "PRD-TH01"],
        },
    },
    {
        "username": "sd_li",
        "display_name": "李服务台",
        "email": "sd_li@ticket-agent.local",
        "phone": "13800001002",
        "roles": [RoleCode.SERVICE_DESK],
    },
    {
        "username": "fe_wang",
        "display_name": "王工程师",
        "email": "fe_wang@ticket-agent.local",
        "phone": "13800002001",
        "roles": [RoleCode.FIELD_ENGINEER],
        "staff": {
            "staff_no": "ST-FE-001",
            "real_name": "王工程师",
            "team": "华东服务站",
            "region": "华东",
            "skills": ["空调维修", "安装"],
            "product_codes": ["PRD-ACX1", "PRD-ACX2"],
            "current_load": 1,
        },
    },
    {
        "username": "fe_zhao",
        "display_name": "赵工程师",
        "email": "fe_zhao@ticket-agent.local",
        "phone": "13800002002",
        "roles": [RoleCode.FIELD_ENGINEER],
        "staff": {
            "staff_no": "ST-FE-002",
            "real_name": "赵工程师",
            "team": "华北服务站",
            "region": "华北",
            "skills": ["空调维修", "温控器"],
            "product_codes": ["PRD-ACX2", "PRD-TH01"],
            "current_load": 0,
        },
    },
    {
        "username": "tl_chen",
        "display_name": "陈主管",
        "email": "tl_chen@ticket-agent.local",
        "phone": "13800003001",
        "roles": [RoleCode.TECH_LEAD],
        "staff": {
            "staff_no": "ST-TL-001",
            "real_name": "陈主管",
            "team": "技术支持组",
            "region": "华东",
            "skills": ["疑难诊断", "升级处理"],
            "product_codes": ["PRD-ACX1", "PRD-ACX2", "PRD-TH01"],
        },
    },
    {
        "username": "ql_sun",
        "display_name": "孙质检",
        "email": "ql_sun@ticket-agent.local",
        "phone": "13800004001",
        "roles": [RoleCode.QUALITY],
    },
    {
        "username": "agent_bot",
        "display_name": "智能体",
        "email": "agent@ticket-agent.local",
        "phone": None,
        "roles": [RoleCode.AGENT],
    },
]

# ---- 产品主数据 ----
PRODUCTS: list[ProductSeed] = [
    {
        "product_code": "PRD-ACX1",
        "product_name": "智能空调 X1",
        "model": "AC-X1",
        "version": "1.0",
        "product_status": ProductStatus.ACTIVE.value,
    },
    {
        "product_code": "PRD-ACX2",
        "product_name": "智能空调 X2",
        "model": "AC-X2",
        "version": "1.0",
        "product_status": ProductStatus.ACTIVE.value,
    },
    {
        "product_code": "PRD-TH01",
        "product_name": "智能温控器 T1",
        "model": "TH-T1",
        "version": "1.0",
        "product_status": ProductStatus.ACTIVE.value,
    },
]

# ---- 客户主数据 ----
CUSTOMERS: list[CustomerSeed] = [
    {
        "customer_no": "CU20250001",
        "customer_name": "华东制造有限公司",
        "customer_type": CustomerType.ENTERPRISE.value,
        "contact_name": "张经理",
        "contact_phone": "13800000001",
        "contact_email": "zhang@huadong-mfg.example",
        "region": "华东",
        "address": "上海市浦东新区张江路 100 号",
        "industry": "装备制造",
        "is_verified": True,
    },
    {
        "customer_no": "CU20250002",
        "customer_name": "北方物流集团",
        "customer_type": CustomerType.ENTERPRISE.value,
        "contact_name": "李经理",
        "contact_phone": "13800000002",
        "contact_email": "li@north-logistics.example",
        "region": "华北",
        "address": "北京市朝阳区建国路 88 号",
        "industry": "物流运输",
        "is_verified": True,
    },
    {
        "customer_no": "CU20250003",
        "customer_name": "个人客户-王五",
        "customer_type": CustomerType.INDIVIDUAL.value,
        "contact_name": "王五",
        "contact_phone": "13900000003",
        "contact_email": None,
        "region": "华南",
        "address": "深圳市南山区科技园路 1 号",
        "industry": None,
        "is_verified": False,
    },
]

# ---- SLA 策略（contract_level × ticket_priority）----
SLA_POLICIES: list[SlaPolicySeed] = [
    {
        "policy_code": "SLA-PREMIUM-CRITICAL",
        "policy_name": "Premium/紧急",
        "contract_level": ContractLevel.PREMIUM.value,
        "ticket_priority": TicketPriority.CRITICAL.value,
        "first_response_minutes": 15,
        "resolution_minutes": 240,
    },
    {
        "policy_code": "SLA-PREMIUM-HIGH",
        "policy_name": "Premium/高",
        "contract_level": ContractLevel.PREMIUM.value,
        "ticket_priority": TicketPriority.HIGH.value,
        "first_response_minutes": 30,
        "resolution_minutes": 480,
    },
    {
        "policy_code": "SLA-STANDARD-HIGH",
        "policy_name": "Standard/高",
        "contract_level": ContractLevel.STANDARD.value,
        "ticket_priority": TicketPriority.HIGH.value,
        "first_response_minutes": 30,
        "resolution_minutes": 720,
    },
    {
        "policy_code": "SLA-STANDARD-MEDIUM",
        "policy_name": "Standard/中",
        "contract_level": ContractLevel.STANDARD.value,
        "ticket_priority": TicketPriority.MEDIUM.value,
        "first_response_minutes": 60,
        "resolution_minutes": 1440,
    },
    {
        "policy_code": "SLA-BASIC-HIGH",
        "policy_name": "Basic/高",
        "contract_level": ContractLevel.BASIC.value,
        "ticket_priority": TicketPriority.HIGH.value,
        "first_response_minutes": 60,
        "resolution_minutes": 1440,
    },
    {
        "policy_code": "SLA-BASIC-MEDIUM",
        "policy_name": "Basic/中",
        "contract_level": ContractLevel.BASIC.value,
        "ticket_priority": TicketPriority.MEDIUM.value,
        "first_response_minutes": 120,
        "resolution_minutes": 2880,
    },
]

# ---- 服务合同 ----
CONTRACTS: list[ContractSeed] = [
    {
        "contract_no": "CT2025-0001",
        "customer_no": "CU20250001",
        "product_code": "PRD-ACX1",
        "contract_level": ContractLevel.PREMIUM.value,
        "contract_status": ContractStatus.ACTIVE.value,
        "policy_code": "SLA-PREMIUM-HIGH",
        "coverage_scope": {"categories": ["FAULT", "MAINTENANCE"]},
        "max_tickets": 50,
        "start_date": "2025-01-01",
        "end_date": "2026-12-31",
    },
    {
        "contract_no": "CT2025-0002",
        "customer_no": "CU20250001",
        "product_code": "PRD-ACX2",
        "contract_level": ContractLevel.STANDARD.value,
        "contract_status": ContractStatus.ACTIVE.value,
        "policy_code": "SLA-STANDARD-HIGH",
        "coverage_scope": {"categories": ["FAULT", "INSTALL", "MAINTENANCE"]},
        "max_tickets": 30,
        "start_date": "2025-01-01",
        "end_date": "2026-12-31",
    },
    {
        "contract_no": "CT2025-0003",
        "customer_no": "CU20250002",
        "product_code": "PRD-TH01",
        "contract_level": ContractLevel.STANDARD.value,
        "contract_status": ContractStatus.ACTIVE.value,
        "policy_code": "SLA-STANDARD-MEDIUM",
        "coverage_scope": {"categories": ["FAULT", "CONSULT"]},
        "max_tickets": 20,
        "start_date": "2025-01-01",
        "end_date": "2026-12-31",
    },
    {
        "contract_no": "CT2025-0004",
        "customer_no": "CU20250003",
        "product_code": "PRD-ACX1",
        "contract_level": ContractLevel.BASIC.value,
        "contract_status": ContractStatus.ACTIVE.value,
        "policy_code": "SLA-BASIC-HIGH",
        "coverage_scope": {"categories": ["FAULT"]},
        "max_tickets": 5,
        "start_date": "2025-06-01",
        "end_date": "2026-05-31",
    },
]

# ---- 知识文章元数据（content 用于 FULLTEXT 检索，阶段 5 再接向量召回）----
KNOWLEDGE_ARTICLES: list[KnowledgeSeed] = [
    {
        "article_code": "KB-ACX1-FAQ-01",
        "title": "智能空调 X1 常见故障排查",
        "knowledge_type": KnowledgeType.FAQ.value,
        "knowledge_status": KnowledgeStatus.PUBLISHED.value,
        "product_code": "PRD-ACX1",
        "applicable_levels": ["PREMIUM", "STANDARD", "BASIC"],
        "version": "1.0",
        "content": (
            "智能空调 X1 不制冷常见原因：1. 滤网积灰堵塞，需清洗；2. 制冷剂不足，需检漏补氟；"
            "3. 外机散热不良，清理冷凝器；4. 温度传感器故障，更换传感器。"
            "排查顺序：先查滤网与外机环境，再测运行电流与压力。"
        ),
        "summary": "X1 不制冷的四类常见原因与排查顺序",
        "keywords": ["不制冷", "滤网", "制冷剂", "传感器", "X1"],
    },
    {
        "article_code": "KB-ACX1-MANUAL-01",
        "title": "智能空调 X1 安装手册",
        "knowledge_type": KnowledgeType.MANUAL.value,
        "knowledge_status": KnowledgeStatus.PUBLISHED.value,
        "product_code": "PRD-ACX1",
        "applicable_levels": ["PREMIUM", "STANDARD"],
        "version": "1.0",
        "content": (
            "智能空调 X1 安装要点：内外机落差不大于 5 米，管路长度不大于 15 米；"
            "安装后抽真空 15 分钟以上，保压 24 小时无泄漏；首次上电待机 8 小时再开机。"
        ),
        "summary": "X1 安装落差、管路、抽真空与保压要求",
        "keywords": ["安装", "抽真空", "保压", "落差", "X1"],
    },
    {
        "article_code": "KB-ACX2-FAQ-01",
        "title": "智能空调 X2 固件升级指引",
        "knowledge_type": KnowledgeType.FAQ.value,
        "knowledge_status": KnowledgeStatus.PUBLISHED.value,
        "product_code": "PRD-ACX2",
        "applicable_levels": ["PREMIUM", "STANDARD", "BASIC"],
        "version": "1.0",
        "content": (
            "X2 固件升级：在服务模式下进入固件更新，选择对应版本包，升级过程不可断电；"
            "升级完成后恢复出厂设置并重新配网。若升级失败，使用应急 U 盘恢复模式。"
        ),
        "summary": "X2 固件升级步骤与失败恢复",
        "keywords": ["固件", "升级", "配网", "X2"],
    },
    {
        "article_code": "KB-TH01-CASE-01",
        "title": "智能温控器 T1 离线典型案例",
        "knowledge_type": KnowledgeType.CASE.value,
        "knowledge_status": KnowledgeStatus.PUBLISHED.value,
        "product_code": "PRD-TH01",
        "applicable_levels": ["STANDARD", "BASIC"],
        "version": "1.0",
        "content": (
            "温控器 T1 频繁离线案例：现场 WiFi 信号弱导致丢包，更换为 5G 频段并加装中继后恢复；"
            "另一案例为电源适配器老化，输出电压偏低，更换适配器后稳定。"
        ),
        "summary": "T1 离线的两类现场原因与处置",
        "keywords": ["离线", "WiFi", "电源", "T1"],
    },
]

# ---- 外部 ID 映射示例（ERP 客户编码映射）----
EXTERNAL_MAPPINGS: list[ExternalMappingSeed] = [
    {
        "customer_no": "CU20250001",
        "internal_type": "customer",
        "external_source": "ERP",
        "external_type": "customer",
        "external_id": "ERP-CUST-10001",
        "mapping_meta": {"synced_at": "2025-01-10T08:00:00Z"},
    },
    {
        "customer_no": "CU20250002",
        "internal_type": "customer",
        "external_source": "ERP",
        "external_type": "customer",
        "external_id": "ERP-CUST-10002",
        "mapping_meta": {"synced_at": "2025-01-10T08:00:00Z"},
    },
]

# ---- 演示业务数据：1 条报障请求 + 1 条在途工单 + 当前派单 ----
DEMO_REQUESTS: list[DemoRequestSeed] = [
    {
        "request_no": "REQ-DEMO-0001",
        "customer_no": "CU20250001",
        "product_code": "PRD-ACX1",
        "contract_no": "CT2025-0001",
        "channel": "PHONE",
        "contact_name": "张经理",
        "contact_phone": "13800000001",
        "symptom": "车间 X1 空调不制冷，影响产线温度控制",
        "priority": TicketPriority.HIGH.value,
    },
]

DEMO_TICKETS: list[DemoTicketSeed] = [
    {
        "ticket_no": "TKT-DEMO-0001",
        "title": "车间 X1 空调不制冷",
        "description": "客户报障：华东制造车间 X1 空调不制冷，已登记报障请求 REQ-DEMO-0001。",
        "customer_no": "CU20250001",
        "product_code": "PRD-ACX1",
        "contract_no": "CT2025-0001",
        "category": "FAULT",
        "ticket_priority": TicketPriority.HIGH.value,
        "ticket_status": TicketStatus.ASSIGNED.value,
        "assigned_staff_username": "fe_wang",
        "need_confirmation": True,
    },
]

# 演示派单：将 TKT-DEMO-0001 派给 fe_wang，当前有效
DEMO_ASSIGNMENTS: list[DemoAssignmentSeed] = [
    {
        "ticket_no": "TKT-DEMO-0001",
        "to_staff_username": "fe_wang",
        "assigned_by": "sd_zhang",
        "reason": "初始派单：华东区域、技能匹配",
        "assignment_status": "ACCEPTED",
        "is_current": True,
    },
]
