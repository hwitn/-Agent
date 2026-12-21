"""RBAC 依赖测试：require_roles 命中放行 / 未命中 403（阶段 3e）。"""

from __future__ import annotations

import pytest
from app.api.v1.deps import require_roles
from app.core.exceptions import ForbiddenError
from app.schemas.auth import Principal


def _principal(*roles: str) -> Principal:
    return Principal(id=1, username="alice", roles=list(roles))


def test_require_roles_allows_matching_role() -> None:
    checker = require_roles("admin", "service_desk")
    assert checker(_principal("service_desk")) is not None


def test_require_roles_no_allowed_means_pass_through() -> None:
    checker = require_roles()
    assert checker(_principal("csr")) is not None


def test_require_roles_denies_unmatched_role_with_403() -> None:
    checker = require_roles("admin")
    with pytest.raises(ForbiddenError) as exc_info:
        checker(_principal("csr"))
    assert exc_info.value.http_status == 403
    assert exc_info.value.code == 20004
