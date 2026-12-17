"""Repository 基类：统一软删除、乐观锁（lock_version）、分页。

分层约定（见《阶段 3 计划》六、3c 与《开发指导》）：
- ``BaseRepository`` 用于继承 ``AuditMixin`` 的业务表（含 is_deleted / lock_version），
  提供 get / list / create / update（乐观锁）/ soft_delete / get_by_id_optimistic；
- ``AppendOnlyRepository`` 用于继承 ``AppendOnlyMixin`` 的追加表，仅暴露
  get / list / create，不提供 update / delete（应用层禁止更新删除）；
- 跨域只读：对方 Service 仅通过本层暴露的只读方法访问，禁止跨层 import Model 直查。

乐观锁列名集中为常量 ``LOCK_VERSION_COL``（值 ``lock_version``），与
``app/db/base.py`` 的 ``AuditMixin.lock_version`` 保持一致；列名若变更仅改这两处。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic, TypeVar, cast

from sqlalchemy import func, select, update

from app.core.exceptions import ConcurrencyConflictError, NotFoundError
from app.db.base import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import CursorResult
    from sqlalchemy.ext.asyncio import AsyncSession

# 公共列名常量，避免散落硬编码
ID_COL = "id"
IS_DELETED_COL = "is_deleted"
LOCK_VERSION_COL = "lock_version"

T = TypeVar("T", bound=Base)


@dataclass
class PageResult(Generic[T]):
    """Repository 层分页结果；Service/API 层再映射为 ``schemas.PageData``。"""

    items: list[T]
    total: int
    page: int
    page_size: int


class _ReadRepository(Generic[T]):
    """读 + 新增能力基类（业务表与追加表共享）。"""

    model: type[T]
    supports_soft_delete: bool = True

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _col(self, name: str) -> Any:
        return getattr(self.model, name)

    async def get(self, entity_id: int, *, include_deleted: bool = False) -> T | None:
        stmt = select(self.model).where(self._col(ID_COL) == entity_id)
        if self.supports_soft_delete and not include_deleted:
            stmt = stmt.where(self._col(IS_DELETED_COL).is_(False))
        return await self.session.scalar(stmt)

    async def get_or_404(self, entity_id: int, *, include_deleted: bool = False) -> T:
        entity = await self.get(entity_id, include_deleted=include_deleted)
        if entity is None:
            raise NotFoundError(f"{self.model.__name__} 不存在: {entity_id}")
        return entity

    async def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: list[Any] | None = None,
        order_by: Any = None,
        include_deleted: bool = False,
    ) -> PageResult[T]:
        stmt = select(self.model)
        if self.supports_soft_delete and not include_deleted:
            stmt = stmt.where(self._col(IS_DELETED_COL).is_(False))
        if filters:
            stmt = stmt.where(*filters)

        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        total = int(total or 0)

        order = order_by if order_by is not None else self._col(ID_COL).desc()
        stmt = stmt.order_by(order).offset((page - 1) * page_size).limit(page_size)
        items = list((await self.session.execute(stmt)).scalars().all())
        return PageResult(items=items, total=total, page=page, page_size=page_size)

    async def create(self, **kwargs: Any) -> T:
        entity = self.model(**kwargs)
        self.session.add(entity)
        await self.session.flush()
        await self.session.refresh(entity)
        return entity


class BaseRepository(_ReadRepository[T]):
    """业务表（AuditMixin）Repository：含乐观锁 update 与软删除。"""

    supports_soft_delete: bool = True

    async def get_by_id_optimistic(self, entity_id: int) -> tuple[T, int]:
        """读取实体及其当前 lock_version，供读-改-写流程做并发校验。"""
        entity = await self.get_or_404(entity_id)
        version = int(getattr(entity, LOCK_VERSION_COL))
        return entity, version

    async def update(
        self,
        entity_id: int,
        values: dict[str, Any],
        expected_version: int,
    ) -> T:
        """乐观锁更新：``WHERE id = ? AND lock_version = ?``，命中后 ``lock_version + 1``。

        rowcount 为 0 时区分「不存在」与「版本冲突」：按 id 复查，存在则抛
        ``ConcurrencyConflictError``，否则抛 ``NotFoundError``。
        ``values`` 中若含 ``lock_version`` 会被忽略（由本方法自增管理）。
        """
        lock_col = self._col(LOCK_VERSION_COL)
        payload = {k: v for k, v in values.items() if k != LOCK_VERSION_COL}
        payload[LOCK_VERSION_COL] = lock_col + 1
        stmt = (
            update(self.model)
            .where(self._col(ID_COL) == entity_id)
            .where(lock_col == expected_version)
            .values(**payload)
        )
        result = cast("CursorResult[Any]", await self.session.execute(stmt))
        if result.rowcount == 0:
            existing = await self.session.scalar(
                select(self.model).where(self._col(ID_COL) == entity_id)
            )
            if existing is None:
                raise NotFoundError(f"{self.model.__name__} 不存在: {entity_id}")
            raise ConcurrencyConflictError()
        return await self.get_or_404(entity_id, include_deleted=True)

    async def soft_delete(self, entity_id: int, expected_version: int) -> None:
        """软删除：置 ``is_deleted=True``，同样受乐观锁保护。"""
        lock_col = self._col(LOCK_VERSION_COL)
        stmt = (
            update(self.model)
            .where(self._col(ID_COL) == entity_id)
            .where(self._col(IS_DELETED_COL).is_(False))
            .where(lock_col == expected_version)
            .values(is_deleted=True, **{LOCK_VERSION_COL: lock_col + 1})
        )
        result = cast("CursorResult[Any]", await self.session.execute(stmt))
        if result.rowcount == 0:
            existing = await self.get(entity_id, include_deleted=True)
            if existing is None:
                raise NotFoundError(f"{self.model.__name__} 不存在: {entity_id}")
            raise ConcurrencyConflictError()


class AppendOnlyRepository(_ReadRepository[T]):
    """追加表（AppendOnlyMixin）Repository：仅 get / list / create。"""

    supports_soft_delete: bool = False
