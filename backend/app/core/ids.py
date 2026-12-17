"""业务编号生成器：工单 / 报障请求号。

格式：前缀 + UTC 时间戳（微秒）+ 4 位十六进制随机后缀，保证高并发下唯一。
编号仅用于展示与幂等定位，不参与业务排序；唯一性由 DB 唯一索引兜底。
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime


def _compact_utc() -> str:
    return datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")


def generate_ticket_no() -> str:
    """生成工单编号，前缀 ``T``。"""
    return f"T{_compact_utc()}{secrets.token_hex(2).upper()}"


def generate_request_no() -> str:
    """生成服务请求（报障）编号，前缀 ``R``。"""
    return f"R{_compact_utc()}{secrets.token_hex(2).upper()}"
