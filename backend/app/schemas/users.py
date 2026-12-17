"""用户管理 DTO（请求入参，Service 与 API 层共用）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    display_name: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    customer_id: int | None = None
    role_ids: list[int] = Field(default_factory=list)


class UserUpdate(BaseModel):
    """更新用户信息；lock_version 用于乐观锁校验（必填，由前端回传）。"""

    lock_version: int
    display_name: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    user_status: str | None = Field(default=None, max_length=16)
    customer_id: int | None = None


class RoleAssign(BaseModel):
    """全量替换用户角色。"""

    role_ids: list[int]


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=6, max_length=128)
