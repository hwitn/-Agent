"""数据访问层（Repository 模式）。

每个聚合根一个 Repository，只做纯数据访问与数据级权限过滤条件注入；
不做业务判断、不做跨表事务编排（交给 Service 层）。

分层约定（阶段 3 六.8 / 七.3）：跨域只读访问一律走对方暴露的 Repository
方法，禁止跨层 import Model 直查。
"""

from __future__ import annotations

from app.repositories.actions import ServiceActionPartRepository, ServiceActionRepository
from app.repositories.assignments import AssignmentRepository
from app.repositories.audit import AgentToolEventRepository, AuditLogRepository
from app.repositories.auth import (
    PermissionRepository,
    RolePermissionRepository,
    RoleRepository,
    UserRepository,
    UserRoleRepository,
)
from app.repositories.base import (
    AppendOnlyRepository,
    BaseRepository,
    PageResult,
)
from app.repositories.customers import (
    CustomerRepository,
    ServiceContractRepository,
    SlaPolicyRepository,
)
from app.repositories.escalations import TicketEscalationRepository
from app.repositories.feedbacks import CustomerFeedbackRepository
from app.repositories.knowledge import KnowledgeArticleRepository
from app.repositories.mappings import ExternalIdMappingRepository, MappingRepository
from app.repositories.master import ProductRepository, StaffRepository
from app.repositories.requests import ServiceRequestRepository
from app.repositories.status_history import TicketStatusHistoryRepository
from app.repositories.tickets import TicketMessageRepository, TicketRepository

__all__ = [
    "AgentToolEventRepository",
    "AppendOnlyRepository",
    "AssignmentRepository",
    "AuditLogRepository",
    "BaseRepository",
    "CustomerFeedbackRepository",
    "CustomerRepository",
    "ExternalIdMappingRepository",
    "KnowledgeArticleRepository",
    "MappingRepository",
    "PageResult",
    "PermissionRepository",
    "ProductRepository",
    "RolePermissionRepository",
    "RoleRepository",
    "ServiceActionPartRepository",
    "ServiceActionRepository",
    "ServiceContractRepository",
    "ServiceRequestRepository",
    "SlaPolicyRepository",
    "StaffRepository",
    "TicketEscalationRepository",
    "TicketMessageRepository",
    "TicketRepository",
    "TicketStatusHistoryRepository",
    "UserRepository",
    "UserRoleRepository",
]
