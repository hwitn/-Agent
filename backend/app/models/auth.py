"""权限与用户域模型（RBAC 三表 + 登录账号 + 用户角色关联）。

对应《数据库设计文档》11.1 ~ 11.5。枚举列统一存 VARCHAR，业务层用
``app.models.enums`` 强类型约束（DB 端不建 CHECK，约束在 Service 层）。
"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, UTC_DATETIME, AuditMixin, Base, PKeyMixin
from app.models.enums import UserStatus


class Role(Base, PKeyMixin, AuditMixin):
    """角色（预置 6 类，见种子数据）。"""

    __tablename__ = "roles"

    role_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    role_name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Permission(Base, PKeyMixin, AuditMixin):
    """权限点（如 ticket:create）。"""

    __tablename__ = "permissions"

    perm_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    perm_name: Mapped[str] = mapped_column(String(128), nullable=False)
    module: Mapped[str | None] = mapped_column(String(32), nullable=True)


class RolePermission(Base, PKeyMixin, AuditMixin):
    """角色-权限关联。"""

    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint(
            "role_id", "permission_id", name="uk_role_permissions_role_id_permission_id"
        ),
    )

    role_id: Mapped[int] = mapped_column(
        PK_BIGINT, ForeignKey("roles.id", name="fk_role_permissions_role_id_roles"), nullable=False
    )
    permission_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("permissions.id", name="fk_role_permissions_permission_id_permissions"),
        nullable=False,
    )


class User(Base, PKeyMixin, AuditMixin):
    """登录账号。终端客户账号通过 customer_id 绑定客户实现数据级隔离。"""

    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_status: Mapped[str] = mapped_column(
        String(16), default=UserStatus.ACTIVE.value, nullable=False
    )
    last_login_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    customer_id: Mapped[int | None] = mapped_column(
        PK_BIGINT, ForeignKey("customers.id", name="fk_users_customer_id_customers"), nullable=True
    )
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_source: Mapped[str | None] = mapped_column(String(64), nullable=True)


class UserRole(Base, PKeyMixin, AuditMixin):
    """用户-角色关联。"""

    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uk_user_roles_user_id_role_id"),)

    user_id: Mapped[int] = mapped_column(
        PK_BIGINT, ForeignKey("users.id", name="fk_user_roles_user_id_users"), nullable=False
    )
    role_id: Mapped[int] = mapped_column(
        PK_BIGINT, ForeignKey("roles.id", name="fk_user_roles_role_id_roles"), nullable=False
    )
