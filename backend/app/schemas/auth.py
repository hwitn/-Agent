"""鉴权相关 DTO（见 ADR-0005）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Principal(BaseModel):
    """当前登录主体：从 JWT 解析出的身份与角色声明。

    ``username`` 同时携带，供审计字段（created_by / operator）直接落库，
    避免 Service 反查用户表。系统触发（非用户请求）时 username 为空串，
    Service 应回退为 ``"system"``。
    """

    id: int
    username: str = ""
    roles: list[str] = Field(default_factory=list)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str
