"""角色与权限管理 DTO（请求入参，Service 与 API 层共用）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class RoleCreate(BaseModel):
    role_code: str = Field(min_length=2, max_length=32)
    role_name: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=255)
    is_system: bool = False
    permission_ids: list[int] = Field(default_factory=list)


class RoleUpdate(BaseModel):
    lock_version: int
    role_name: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=255)


class PermissionCreate(BaseModel):
    perm_code: str = Field(min_length=2, max_length=64)
    perm_name: str = Field(min_length=1, max_length=128)
    module: str | None = Field(default=None, max_length=32)


class PermissionUpdate(BaseModel):
    lock_version: int
    perm_name: str | None = Field(default=None, max_length=128)
    module: str | None = Field(default=None, max_length=32)


class PermissionAssign(BaseModel):
    """全量替换角色的权限点。"""

    permission_ids: list[int]
