"""v1 路由聚合。按资源挂载端点，阶段 3 起逐步增加。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    customers,
    health,
    knowledge,
    requests,
    tickets,
)

api_v1_router = APIRouter()

api_v1_router.include_router(health.router, prefix="/health", tags=["system"])
api_v1_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# 阶段 3f：Agent 工具端点（薄包装 Service 层）
api_v1_router.include_router(tickets.router, prefix="/tickets", tags=["tickets"])
api_v1_router.include_router(customers.router, prefix="/customers", tags=["customers"])
api_v1_router.include_router(requests.router, prefix="/requests", tags=["requests"])
api_v1_router.include_router(
    knowledge.router, prefix="/knowledge", tags=["knowledge"]
)
