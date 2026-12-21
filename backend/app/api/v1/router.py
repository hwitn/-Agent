"""v1 路由聚合。按资源挂载端点，阶段 3 起逐步增加。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import auth, health

api_v1_router = APIRouter()

api_v1_router.include_router(health.router, prefix="/health", tags=["system"])
api_v1_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# 阶段 3f 起逐步挂载：
# api_v1_router.include_router(tickets.router, prefix="/tickets", tags=["tickets"])
# api_v1_router.include_router(customers.router, prefix="/customers", tags=["customers"])
# api_v1_router.include_router(knowledge.router, prefix="/knowledge", tags=["knowledge"])
# api_v1_router.include_router(agent.router, prefix="/agent", tags=["agent"])
