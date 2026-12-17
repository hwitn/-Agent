"""审计服务（混合方案）：统一快照序列化 + 脱敏 + 写入，Service 显式一行调用。

设计取舍（阶段 3d 审计策略确认）：
- 纯自动（装饰器切面）无法表达业务语义（如状态变更 from→to），且跨表写操作
  无法推断审计粒度，故不采用；
- 纯手动易漏、快照序列化样板重复；
- 混合：``snapshot()`` 统一做 ORM→JSON 序列化与敏感字段脱敏，吃掉样板；
  Service 写方法显式调 ``AuditService.record()`` 一行，业务语义由调用方掌控；
  防漏靠约定 + 每个写 Service 的单测断言 record 被调用（见 ``no_audit`` 标记）。

审计记录与业务写操作共用同一 session，由 ``get_db`` 统一提交/回滚，保证一致。
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum, StrEnum
from typing import TYPE_CHECKING, Any

from app.core.logging import get_trace_id
from app.repositories.audit import AuditLogRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.db.base import Base
    from app.models.audit_log import AuditLog

# 落审计快照前必须脱敏的字段名（大小写不敏感匹配列名）。
_SENSITIVE_FIELDS: frozenset[str] = frozenset(
    {"password_hash", "password", "secret", "token", "refresh_token", "access_token"}
)


def _jsonable(value: Any) -> Any:
    """将任意值转为可 JSON 序列化的标量/容器，保证审计写入不抛序列化异常。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (StrEnum, IntEnum)):
        return value.value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    return str(value)


def snapshot(entity: Base | None) -> dict[str, Any] | None:
    """将 ORM 实体序列化为可落 JSON 的审计快照；敏感字段自动脱敏为 ``"***"``。

    遍历 ``entity.__table__.columns`` 取值（含数据库实际列，排除 relationship）。
    ``entity is None`` 时返回 ``None``（用于 create 前的 before 快照）。
    """
    if entity is None:
        return None
    out: dict[str, Any] = {}
    for col in entity.__table__.columns:
        name = col.name
        if name.lower() in _SENSITIVE_FIELDS:
            out[name] = "***"
            continue
        out[name] = _jsonable(getattr(entity, name))
    return out


def _coerce(value: Base | dict[str, Any] | None) -> dict[str, Any] | None:
    """before/after 参数：已是 dict 则直传（允许 Service 自定义快照），否则走 snapshot。"""
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    return snapshot(value)


def no_audit(func: Any) -> Any:
    """标记装饰器：显式声明某写方法无需审计（如系统内部批量、幂等同步）。

    仅作文档与单测扫描标记，运行时无行为。未标记的写方法应在单测中断言
    ``AuditService.record`` 被调用，防止遗漏。
    """
    func.__no_audit__ = True
    return func


class AuditService:
    """审计写入服务：与业务写操作同事务，由 ``get_db`` 统一提交。"""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = AuditLogRepository(session)

    async def record(
        self,
        entity_type: str,
        entity_id: int,
        action: str,
        operator: str,
        *,
        before: Base | dict[str, Any] | None = None,
        after: Base | dict[str, Any] | None = None,
        trace_id: str | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        """写入一条审计日志。

        Args:
            entity_type: 业务实体类型（如 ``"ticket"`` / ``"user"``），对应表的语义名。
            entity_id: 被操作实体的主键。
            action: 动作（如 ``"create"`` / ``"update"`` / ``"status_change"``）。
            operator: 操作人 username；空串回退为 ``"system"``。
            before: 变更前快照，ORM 实体或已构造 dict；create 传 None。
            after: 变更后快照，ORM 实体或已构造 dict；delete 传 None。
            trace_id: 默认取当前请求上下文的 trace_id。
            ip_address: 可选，来自请求。
        """
        effective_operator = operator or "system"
        return await self._repo.create(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            operator=effective_operator,
            created_by=effective_operator,
            before_snapshot=_coerce(before),
            after_snapshot=_coerce(after),
            trace_id=trace_id or get_trace_id() or None,
            ip_address=ip_address,
        )
