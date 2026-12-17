"""员工 / 产品主数据 DTO（请求入参，Service 与 API 层共用）。"""

from __future__ import annotations

from datetime import date  # noqa: TC003  # pydantic 运行时需解析前向引用
from typing import Any

from pydantic import BaseModel, Field


class StaffCreate(BaseModel):
    user_id: int
    staff_no: str = Field(min_length=2, max_length=32)
    real_name: str = Field(min_length=1, max_length=64)
    staff_status: str | None = Field(default=None, max_length=16)
    team: str | None = Field(default=None, max_length=64)
    region: str | None = Field(default=None, max_length=64)
    skills: list[Any] | None = None
    product_ids: list[Any] | None = None
    current_load: int | None = Field(default=None, ge=0)
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)


class StaffUpdate(BaseModel):
    lock_version: int
    real_name: str | None = Field(default=None, max_length=64)
    staff_status: str | None = Field(default=None, max_length=16)
    team: str | None = Field(default=None, max_length=64)
    region: str | None = Field(default=None, max_length=64)
    skills: list[Any] | None = None
    product_ids: list[Any] | None = None
    current_load: int | None = Field(default=None, ge=0)
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)


class ProductCreate(BaseModel):
    product_code: str = Field(min_length=2, max_length=32)
    product_name: str = Field(min_length=1, max_length=128)
    model: str | None = Field(default=None, max_length=64)
    version: str = Field(min_length=1, max_length=32)
    product_status: str | None = Field(default=None, max_length=16)
    released_at: date | None = None
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)


class ProductUpdate(BaseModel):
    lock_version: int
    product_name: str | None = Field(default=None, max_length=128)
    model: str | None = Field(default=None, max_length=64)
    version: str | None = Field(default=None, max_length=32)
    product_status: str | None = Field(default=None, max_length=16)
    released_at: date | None = None
    external_id: str | None = Field(default=None, max_length=128)
    external_source: str | None = Field(default=None, max_length=64)
