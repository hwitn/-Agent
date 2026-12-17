"""Service 基类：统一 operator 解析与分页结果转换（阶段 3d 样板）。

所有业务 Service 继承本类，构造注入 ``session + principal``：
- ``_operator``：principal.username 为空（系统触发）时回退 ``"system"``，
  直接用于审计字段 created_by / operator；
- ``to_page_data``：将 Repository 的 ``PageResult[ORM]`` 转为 API 层可直接
  序列化的 ``PageData``，用 ``snapshot`` 统一序列化并脱敏。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generic, TypeVar

from app.core.response import PageData
from app.services.audit import snapshot

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.db.base import Base
    from app.repositories.base import PageResult
    from app.schemas.auth import Principal

T = TypeVar("T", bound="Base")


class BaseService(Generic[T]):
    """业务 Service 基类。"""

    def __init__(self, session: AsyncSession, principal: Principal) -> None:
        self._session = session
        self._principal = principal

    @property
    def _operator(self) -> str:
        return self._principal.username or "system"

    @staticmethod
    def to_page_data(result: PageResult[T]) -> PageData[dict[str, Any]]:
        """分页结果 → 可序列化 PageData，每项经 snapshot 脱敏后输出。"""
        return PageData(
            items=[snapshot(item) or {} for item in result.items],
            total=result.total,
            page=result.page,
            page_size=result.page_size,
        )
