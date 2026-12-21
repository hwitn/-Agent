"""FastAPI 应用入口：装配中间件、路由、全局异常处理。

启动：uvicorn app.main:app --reload（从 backend/ 目录运行）
接口文档：/docs （OpenAPI 为唯一接口真相源，见《开发指导》第十四章）
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.exceptions import AppError, ErrorCode
from app.core.logging import configure_logging, get_logger, get_trace_id
from app.core.middleware import TRACE_ID_HEADER, TraceIDMiddleware
from app.core.redis import close_redis
from app.core.response import error as error_response

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging(settings.log_level)
    logger = get_logger("startup")
    logger.info("app.startup", env=settings.app_env, app=settings.app_name)
    yield
    await close_redis()
    logger.info("app.shutdown")


def register_exception_handlers(app: FastAPI) -> None:
    """全局异常 → 统一响应结构 {code, message, data, trace_id}。"""

    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=error_response(exc.code, exc.message, get_trace_id(), exc.data),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_response(
                ErrorCode.PARAM_VALIDATION_ERROR, "参数校验失败", get_trace_id(), exc.errors()
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = ErrorCode.INTERNAL_ERROR if exc.status_code >= 500 else ErrorCode.BUSINESS_ERROR
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(code, str(exc.detail), get_trace_id()),
        )

    @app.exception_handler(Exception)
    async def _unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        get_logger("app").exception("unhandled_exception", error=str(exc))
        return JSONResponse(
            status_code=500,
            content=error_response(ErrorCode.INTERNAL_ERROR, "服务器内部错误", get_trace_id()),
        )


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        debug=settings.app_debug,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[TRACE_ID_HEADER],
    )
    app.add_middleware(TraceIDMiddleware)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    register_exception_handlers(app)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app", host=settings.app_host, port=settings.app_port, reload=settings.app_debug
    )
