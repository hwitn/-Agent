"""统一响应结构（见《开发指导》第六章）：{code, message, data, trace_id}。"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应包装。code=0 成功，非 0 为业务错误码。"""

    code: int = 0
    message: str = "success"
    data: T | None = None
    trace_id: str = ""


class PageData(BaseModel, Generic[T]):
    """分页数据结构：列表接口统一返回此结构作为 data。"""

    items: list[T]
    total: int
    page: int
    page_size: int


def success(data: Any = None, message: str = "success", trace_id: str = "") -> dict[str, Any]:
    return {"code": 0, "message": message, "data": data, "trace_id": trace_id}


def error(
    code: int, message: str, trace_id: str = "", data: Any = None
) -> dict[str, Any]:
    return {"code": code, "message": message, "data": data, "trace_id": trace_id}
