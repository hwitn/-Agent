"""业务异常与错误码表（见《开发指导》6.3）。

错误码分段：
  1xxxx 参数校验  2xxxx 权限/鉴权  3xxxx 业务规则  4xxxx 外部依赖  5xxxx 系统异常
"""

from __future__ import annotations

from typing import Any


class ErrorCode:
    """统一错误码常量。新增错误码须在此集中登记，禁止散落硬编码。"""

    SUCCESS = 0

    # 1xxxx 参数校验
    PARAM_VALIDATION_ERROR = 10000
    PARAM_MISSING = 10001
    PARAM_INVALID = 10002

    # 2xxxx 权限 / 鉴权
    UNAUTHORIZED = 20001
    TOKEN_EXPIRED = 20002
    TOKEN_INVALID = 20003
    FORBIDDEN = 20004
    TOKEN_REVOKED = 20005

    # 3xxxx 业务规则
    BUSINESS_ERROR = 30000
    STATE_TRANSITION_INVALID = 30001
    IDEMPOTENCY_CONFLICT = 30002
    RESOURCE_NOT_FOUND = 30004
    CONCURRENCY_CONFLICT = 30005

    # 4xxxx 外部依赖
    EXTERNAL_ERROR = 40000
    EXTERNAL_TIMEOUT = 40001

    # 5xxxx 系统异常
    INTERNAL_ERROR = 50000


class AppError(Exception):
    """业务异常基类。所有可控业务错误抛此异常，由全局处理器转为统一响应。"""

    def __init__(
        self,
        code: int,
        message: str,
        http_status: int = 400,
        data: Any = None,
    ) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status
        self.data = data
        super().__init__(message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "未登录或登录已失效") -> None:
        super().__init__(ErrorCode.UNAUTHORIZED, message, http_status=401)


class ForbiddenError(AppError):
    def __init__(self, message: str = "无权限执行此操作") -> None:
        super().__init__(ErrorCode.FORBIDDEN, message, http_status=403)


class TokenRevokedError(AppError):
    """token 已被吊销（jti 在黑名单），对应登出/刷新轮换后失效。"""

    def __init__(self, message: str = "登录已失效，请重新登录") -> None:
        super().__init__(ErrorCode.TOKEN_REVOKED, message, http_status=401)


class NotFoundError(AppError):
    def __init__(self, message: str = "资源不存在") -> None:
        super().__init__(ErrorCode.RESOURCE_NOT_FOUND, message, http_status=404)


class ConcurrencyConflictError(AppError):
    def __init__(self, message: str = "数据已被他人修改，请刷新后重试") -> None:
        super().__init__(ErrorCode.CONCURRENCY_CONFLICT, message, http_status=409)
