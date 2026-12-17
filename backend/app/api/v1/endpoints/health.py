"""健康检查端点：供负载均衡 / 容器探针使用。

设计为韧性探测：DB/Redis 不可达时返回 200 + 状态 degraded，不使探针整体失败导致
容器被重启（DB 故障应由熔断与告警处理，而非反复重启应用）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from app.core.logging import get_logger, get_trace_id
from app.core.response import success
from app.db.session import ping_db

if TYPE_CHECKING:
    from typing import Any

router = APIRouter()
logger = get_logger(__name__)


@router.get("")
async def health_check() -> dict[str, Any]:
    db_ok = await ping_db()
    status = "ok" if db_ok else "degraded"
    return success(
        {"status": status, "db": "up" if db_ok else "down"},
        trace_id=get_trace_id(),
    )
