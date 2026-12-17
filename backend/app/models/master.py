"""员工与产品主数据模型（11.6 staff、11.7 products）。"""

from datetime import date
from typing import Any

from sqlalchemy import JSON, Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK_BIGINT, AuditMixin, Base, PKeyMixin
from app.models.enums import ProductStatus, StaffStatus


class Staff(Base, PKeyMixin, AuditMixin):
    """处理人员技能档案（1—1 关联 users）。"""

    __tablename__ = "staff"

    user_id: Mapped[int] = mapped_column(
        PK_BIGINT,
        ForeignKey("users.id", name="fk_staff_user_id_users"),
        nullable=False,
        unique=True,
    )
    staff_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    real_name: Mapped[str] = mapped_column(String(64), nullable=False)
    staff_status: Mapped[str] = mapped_column(
        String(16), default=StaffStatus.ONLINE.value, nullable=False
    )
    team: Mapped[str | None] = mapped_column(String(64), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    skills: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    product_ids: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    current_load: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_source: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Product(Base, PKeyMixin, AuditMixin):
    """产品主数据（知识按 product_code + version 过滤）。"""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("product_code", "version", name="uk_products_product_code_version"),
    )

    product_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    product_status: Mapped[str] = mapped_column(
        String(16), default=ProductStatus.ACTIVE.value, nullable=False
    )
    released_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
