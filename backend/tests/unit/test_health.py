"""健康检查端点测试：验证统一响应结构与 trace_id 贯穿。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_returns_unified_response(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["message"] == "success"
    assert isinstance(body["data"], dict)
    assert body["data"]["status"] in {"ok", "degraded"}
    # trace_id 必须存在（中间件注入）
    assert body["trace_id"]
    # 响应头必须回写 X-Trace-Id
    assert resp.headers.get("X-Trace-Id") == body["trace_id"]
