"""AppendOnlyRepository 约束测试：仅 get / list / create，禁止 update / delete。

以 AuditLogRepository 为追加表代表（audit_log 继承 AppendOnlyMixin）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from app.repositories.audit import AuditLogRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_create_get_list(db_session: AsyncSession) -> None:
    repo = AuditLogRepository(db_session)
    log = await repo.create(
        entity_type="ticket",
        entity_id=1,
        action="CREATE",
        operator="tester",
    )

    assert log.id is not None
    assert (await repo.get(log.id)) is log

    result = await repo.list()
    assert result.total == 1
    assert result.items[0].id == log.id


@pytest.mark.asyncio
async def test_append_only_exposes_no_write_methods(db_session: AsyncSession) -> None:
    repo = AuditLogRepository(db_session)

    assert repo.supports_soft_delete is False
    assert not hasattr(repo, "update")
    assert not hasattr(repo, "soft_delete")
    assert not hasattr(repo, "get_by_id_optimistic")
