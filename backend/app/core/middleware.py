"""HTTP 中间件：trace_id 贯穿 + 请求日志（见《开发指导》第九章）。

trace_id 优先从请求头 X-Trace-Id 透传（便于前端/上游关联），否则生成。
响应回写 X-Trace-Id，结构化日志自动携带。
"""

from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING

from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import bind_trace_id, get_logger

if TYPE_CHECKING:
    from starlette.requests import Request
    from starlette.responses import Response

logger = get_logger(__name__)

TRACE_ID_HEADER = "X-Trace-Id"


class TraceIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        trace_id = request.headers.get(TRACE_ID_HEADER) or uuid.uuid4().hex
        bind_trace_id(trace_id)

        start = time.perf_counter()
        method = request.method
        path = request.url.path
        logger.info("request.start", method=method, path=path)

        try:
            response: Response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.exception("request.error", method=method, path=path, duration_ms=duration_ms)
            raise

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers[TRACE_ID_HEADER] = trace_id
        logger.info(
            "request.end",
            method=method,
            path=path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response
