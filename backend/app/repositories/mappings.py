"""内外 ID 映射 Repository。

约定（阶段 3 七.5）：``external_id_mappings`` 由 Dev_B 建表并提供通用
``MappingRepository``，Dev_A 调用，不自行写表。
"""

from __future__ import annotations

from sqlalchemy import select

from app.models.external_mappings import ExternalIdMapping
from app.repositories.base import BaseRepository


class ExternalIdMappingRepository(BaseRepository[ExternalIdMapping]):
    model = ExternalIdMapping

    async def get_by_external(
        self, external_source: str, external_type: str, external_id: str
    ) -> ExternalIdMapping | None:
        stmt = (
            select(ExternalIdMapping)
            .where(ExternalIdMapping.external_source == external_source)
            .where(ExternalIdMapping.external_type == external_type)
            .where(ExternalIdMapping.external_id == external_id)
            .where(ExternalIdMapping.is_deleted.is_(False))
        )
        return await self.session.scalar(stmt)

    async def get_by_internal(
        self, internal_type: str, internal_id: int
    ) -> list[ExternalIdMapping]:
        stmt = (
            select(ExternalIdMapping)
            .where(ExternalIdMapping.internal_type == internal_type)
            .where(ExternalIdMapping.internal_id == internal_id)
            .where(ExternalIdMapping.is_deleted.is_(False))
        )
        return list((await self.session.execute(stmt)).scalars().all())


MappingRepository = ExternalIdMappingRepository
