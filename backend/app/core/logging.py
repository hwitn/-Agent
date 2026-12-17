"""结构化日志配置（见《开发指导》第九章）。

使用 structlog 输出 JSON 日志，trace_id 通过 contextvars 贯穿请求全链路。
敏感信息（密码、token、客户隐私）禁止直接打印，调用方负责脱敏。
"""

from __future__ import annotations

import logging
import sys
from typing import cast

import structlog
from structlog.contextvars import bind_contextvars, clear_contextvars

_LOG_CONFIGURED = False


def configure_logging(log_level: str = "INFO") -> None:
    """初始化结构化日志。幂等，可多次调用。"""
    global _LOG_CONFIGURED
    if _LOG_CONFIGURED:
        return

    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        cache_logger_on_first_use=True,
    )
    _LOG_CONFIGURED = True


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return cast("structlog.stdlib.BoundLogger", structlog.get_logger(name))


def bind_trace_id(trace_id: str) -> None:
    """将 trace_id 绑定到当前请求上下文，日志自动携带。"""
    clear_contextvars()
    bind_contextvars(trace_id=trace_id)


def get_trace_id() -> str:
    return str(structlog.contextvars.get_contextvars().get("trace_id", ""))
