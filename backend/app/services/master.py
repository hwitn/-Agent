"""员工 / 产品主数据 Service（Dev_A 域）。

Staff 与 users 1—1：创建时校验 user_id 存在且未被其他 staff 占用；
staff_no 唯一。Product 校验 product_code 唯一与产品状态枚举。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from app.core.exceptions import AppError, ErrorCode
from app.models.enums import ProductStatus, StaffStatus
from app.models.master import Product, Staff
from app.repositories.auth import UserRepository
from app.repositories.master import ProductRepository, StaffRepository
from app.services.audit import AuditService
from app.services.base import BaseService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.response import PageData
    from app.schemas.auth import Principal
    from app.schemas.master import (
        ProductCreate,
        ProductUpdate,
        StaffCreate,
        StaffUpdate,
    )


def _enum_values(enum_cls: type[Any]) -> set[str]:
    return {e.value for e in enum_cls}


def _create_kwargs(payload: Any, operator: str) -> dict[str, Any]:
    kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
    kwargs["created_by"] = operator
    kwargs["updated_by"] = operator
    return kwargs


def _update_values(payload: Any, operator: str) -> dict[str, Any]:
    values = {
        k: v for k, v in payload.model_dump().items() if k != "lock_version" and v is not None
    }
    values["updated_by"] = operator
    return values


class StaffService(BaseService["Staff"]):
    """处理人员技能档案服务。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = StaffRepository(session)
        self._audit = AuditService(session)
        self._users = UserRepository(session)

    def _validate_status(self, staff_status: str | None) -> None:
        if staff_status is not None and staff_status not in _enum_values(StaffStatus):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"无效的员工状态: {staff_status}")

    async def create(self, payload: StaffCreate) -> Staff:
        self._validate_status(payload.staff_status)
        await self._users.get_or_404(payload.user_id)
        if await self._repo.get_by_user_id(payload.user_id) is not None:
            raise AppError(ErrorCode.BUSINESS_ERROR, "该用户已绑定员工档案")
        if await self._repo.get_by_staff_no(payload.staff_no) is not None:
            raise AppError(ErrorCode.BUSINESS_ERROR, "员工工号已存在")
        staff = await self._repo.create(**_create_kwargs(payload, self._operator))
        await self._audit.record("staff", staff.id, "create", self._operator, after=staff)
        return staff

    async def update(self, staff_id: int, payload: StaffUpdate) -> Staff:
        self._validate_status(payload.staff_status)
        before, _ = await self._repo.get_by_id_optimistic(staff_id)
        updated = await self._repo.update(
            staff_id, _update_values(payload, self._operator), payload.lock_version
        )
        await self._audit.record(
            "staff", staff_id, "update", self._operator, before=before, after=updated
        )
        return updated

    async def delete(self, staff_id: int, lock_version: int) -> None:
        before, _ = await self._repo.get_by_id_optimistic(staff_id)
        await self._repo.soft_delete(staff_id, lock_version)
        await self._audit.record("staff", staff_id, "delete", self._operator, before=before)

    async def get(self, staff_id: int) -> Staff:
        return await self._repo.get_or_404(staff_id)

    async def get_by_user_id(self, user_id: int) -> Staff | None:
        return await self._repo.get_by_user_id(user_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        team: str | None = None,
        region: str | None = None,
        staff_status: str | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if keyword:
            like = f"%{keyword}%"
            filters.append(or_(Staff.staff_no.ilike(like), Staff.real_name.ilike(like)))
        if team:
            filters.append(Staff.team == team)
        if region:
            filters.append(Staff.region == region)
        if staff_status:
            filters.append(Staff.staff_status == staff_status)
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)


class ProductService(BaseService["Product"]):
    """产品主数据服务。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        super().__init__(session, principal)
        self._repo = ProductRepository(session)
        self._audit = AuditService(session)

    def _validate_status(self, product_status: str | None) -> None:
        if product_status is not None and product_status not in _enum_values(ProductStatus):
            raise AppError(ErrorCode.BUSINESS_ERROR, f"无效的产品状态: {product_status}")

    async def create(self, payload: ProductCreate) -> Product:
        self._validate_status(payload.product_status)
        if await self._repo.get_by_product_code(payload.product_code) is not None:
            raise AppError(ErrorCode.BUSINESS_ERROR, "产品编码已存在")
        product = await self._repo.create(**_create_kwargs(payload, self._operator))
        await self._audit.record("product", product.id, "create", self._operator, after=product)
        return product

    async def update(self, product_id: int, payload: ProductUpdate) -> Product:
        self._validate_status(payload.product_status)
        before, _ = await self._repo.get_by_id_optimistic(product_id)
        updated = await self._repo.update(
            product_id, _update_values(payload, self._operator), payload.lock_version
        )
        await self._audit.record(
            "product", product_id, "update", self._operator, before=before, after=updated
        )
        return updated

    async def delete(self, product_id: int, lock_version: int) -> None:
        before, _ = await self._repo.get_by_id_optimistic(product_id)
        await self._repo.soft_delete(product_id, lock_version)
        await self._audit.record("product", product_id, "delete", self._operator, before=before)

    async def get(self, product_id: int) -> Product:
        return await self._repo.get_or_404(product_id)

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        product_status: str | None = None,
    ) -> PageData[dict[str, Any]]:
        filters: list[Any] = []
        if keyword:
            like = f"%{keyword}%"
            filters.append(or_(Product.product_code.ilike(like), Product.product_name.ilike(like)))
        if product_status:
            filters.append(Product.product_status == product_status)
        result = await self._repo.list(page=page, page_size=page_size, filters=filters)
        return self.to_page_data(result)
