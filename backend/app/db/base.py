"""SQLAlchemy 声明基类与公共字段 Mixin（见《开发指导》5.1、数据库设计文档 4.x）。

- MySQL 主键 BIGINT UNSIGNED 自增，SQLite 测试回落为 INTEGER；
- 时间统一 DATETIME(6)（MySQL 微秒精度），无时区，应用层按 UTC 读写；
- AuditMixin：全审计字段 + 乐观锁 lock_version + 软删除；
- AppendOnlyMixin：仅追加历史表用（无 updated 字段，禁止 UPDATE）。

注意：设计文档第三节将乐观锁列命名为 ``version``，但 11.7 products 与
11.19 knowledge_articles 均含业务列 ``version``（产品/文档版本号），二者冲突。
经评估，业务列语义明确且被索引/检索逻辑引用，故将乐观锁列重命名为
``lock_version``（仅本处单点变更，Service 层按此名做 ``WHERE lock_version = ?``
并发校验）。此为对设计文档的有意偏离，已记录待评审确认。
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String
from sqlalchemy.dialects.mysql import BIGINT as MySQLBIGINT
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """所有 ORM 模型的声明基类。"""


def _utcnow() -> datetime:
    from app.core.security import utcnow

    return utcnow()


# 跨方言列类型：生产 MySQL 用 BIGINT UNSIGNED / DATETIME(6)，测试 SQLite 回落
# SQLite 下主键必须编译为 INTEGER 才能成为 rowid 别名并自增（BIGINT 不会自增）。
PK_BIGINT = (
    BigInteger().with_variant(MySQLBIGINT(unsigned=True), "mysql").with_variant(Integer, "sqlite")
)
UTC_DATETIME = DateTime(timezone=False).with_variant(MySQLDateTime(fsp=6), "mysql")


class PKeyMixin:
    """主键：BIGINT UNSIGNED 自增（见 ADR-0008）。"""

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)


class AuditMixin:
    """全表公共审计字段 + 乐观锁 + 软删除。"""

    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, default=_utcnow, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME, default=_utcnow, onupdate=_utcnow, nullable=False
    )
    updated_by: Mapped[str] = mapped_column(
        String(64), default="system", onupdate="system", nullable=False
    )
    lock_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AppendOnlyMixin:
    """仅追加表（状态历史、审计日志、工具事件）：只有创建信息，无 updated 字段。

    此类实体禁止 UPDATE/DELETE（Service 层与迁移层共同约束）。
    """

    created_at: Mapped[datetime] = mapped_column(UTC_DATETIME, default=_utcnow, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
