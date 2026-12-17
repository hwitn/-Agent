"""AuditService 测试：快照序列化/脱敏、写入、operator 回退、trace_id 透传。"""

from __future__ import annotations

from datetime import UTC, datetime

import app.models  # noqa: F401  注册模型，User 才有 __table__
import pytest
from app.core.logging import bind_trace_id
from app.models.auth import User
from app.services.audit import AuditService, snapshot


def test_snapshot_none_returns_none() -> None:
    assert snapshot(None) is None


def test_snapshot_redacts_password_hash() -> None:
    user = User(username="alice", password_hash="secret-hash", display_name="Alice")
    snap = snapshot(user)
    assert snap is not None
    assert snap["password_hash"] == "***"
    assert snap["username"] == "alice"


def test_snapshot_serializes_datetime() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    user = User(username="b", password_hash="x", last_login_at=now)
    snap = snapshot(user)
    assert snap is not None
    assert snap["last_login_at"] == now.isoformat()


@pytest.mark.anyio
async def test_record_writes_audit_log(db_session) -> None:  # type: ignore[no-untyped-def]
    svc = AuditService(db_session)
    log = await svc.record(
        entity_type="user",
        entity_id=1,
        action="create",
        operator="alice",
        after={"username": "alice"},
    )
    assert log.id is not None
    assert log.operator == "alice"
    assert log.created_by == "alice"
    assert log.after_snapshot == {"username": "alice"}
    assert log.before_snapshot is None


@pytest.mark.anyio
async def test_record_operator_empty_falls_back_to_system(db_session) -> None:  # type: ignore[no-untyped-def]
    svc = AuditService(db_session)
    log = await svc.record("ticket", 1, "update", "")
    assert log.operator == "system"
    assert log.created_by == "system"


@pytest.mark.anyio
async def test_record_uses_trace_id_from_context(db_session) -> None:  # type: ignore[no-untyped-def]
    bind_trace_id("trace-xyz")
    svc = AuditService(db_session)
    log = await svc.record("ticket", 1, "create", "bob")
    assert log.trace_id == "trace-xyz"


@pytest.mark.anyio
async def test_record_accepts_orm_entity_as_snapshot(db_session) -> None:  # type: ignore[no-untyped-def]
    user = User(username="carol", password_hash="hidden")
    svc = AuditService(db_session)
    log = await svc.record("user", 1, "create", "carol", after=user)
    assert log.after_snapshot is not None
    assert log.after_snapshot["username"] == "carol"
    assert log.after_snapshot["password_hash"] == "***"
