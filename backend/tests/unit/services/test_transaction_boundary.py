"""事务边界测试（策略 B）：get_db 成功统一 commit，异常自动 rollback。"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import app.db.session as session_mod
import pytest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


class _FakeSession:
    def __init__(self) -> None:
        self.committed = 0
        self.rolled_back = 0

    async def commit(self) -> None:
        self.committed += 1

    async def rollback(self) -> None:
        self.rolled_back += 1

    async def close(self) -> None:
        return None


@pytest.fixture
def fake_session_factory(monkeypatch: pytest.MonkeyPatch) -> _FakeSession:
    sess = _FakeSession()

    @asynccontextmanager
    async def _factory() -> AsyncIterator[_FakeSession]:
        yield sess

    monkeypatch.setattr(session_mod, "AsyncSessionLocal", _factory)
    return sess


@pytest.mark.anyio
async def test_get_db_commits_on_success(fake_session_factory: _FakeSession) -> None:
    gen = session_mod.get_db()
    sess = await gen.__anext__()
    assert sess.committed == 0
    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()
    assert sess.committed == 1
    assert sess.rolled_back == 0


@pytest.mark.anyio
async def test_get_db_rolls_back_on_exception(fake_session_factory: _FakeSession) -> None:
    gen = session_mod.get_db()
    await gen.__anext__()
    with pytest.raises(RuntimeError, match="boom"):
        await gen.athrow(RuntimeError("boom"))
    assert fake_session_factory.committed == 0
    assert fake_session_factory.rolled_back == 1
