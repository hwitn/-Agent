"""员工 / 产品主数据 Repository（Dev_A 域，跨域只读暴露给 Dev_B）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.master import Product, Staff
from app.repositories.base import BaseRepository


class StaffRepository(BaseRepository[Staff]):
    model = Staff

    async def get_by_staff_no(self, staff_no: str) -> Staff | None:
        stmt = select(Staff).where(Staff.staff_no == staff_no).where(Staff.is_deleted.is_(False))
        return await self.session.scalar(stmt)

    async def get_by_user_id(self, user_id: int) -> Staff | None:
        stmt = select(Staff).where(Staff.user_id == user_id).where(Staff.is_deleted.is_(False))
        return await self.session.scalar(stmt)


class ProductRepository(BaseRepository[Product]):
    model = Product

    async def get_by_product_code(self, product_code: str) -> Product | None:
        stmt = (
            select(Product)
            .where(Product.product_code == product_code)
            .where(Product.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)
