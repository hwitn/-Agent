"""应用配置：统一从项目根目录 .env 加载（见 ADR-0002 / 开发指导 2.5）。

密钥、连接串等敏感项只来自环境变量，不入库不入代码。
"""

from __future__ import annotations

import urllib.parse
from functools import lru_cache
from pathlib import Path

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> 上溯 3 级到项目根 TicketAgent/
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]
BACKEND_ROOT: Path = PROJECT_ROOT / "backend"


class Settings(BaseSettings):
    """全局配置。字段名与 .env 键名一致（大小写不敏感）。"""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ===== 应用 =====
    app_env: str = "dev"
    app_name: str = "TicketAgent Backend"
    app_host: str = "127.0.0.1"
    app_port: int = 8001
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"

    secret_key: str = "change-me-in-production"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # ===== MySQL =====
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "ticket_agent"
    mysql_charset: str = "utf8mb4"

    # ===== Redis =====
    redis_host: str = "127.0.0.1"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str | None = None

    # ===== JWT（见 ADR-0005）=====
    jwt_secret_key: str = "change-me-jwt-secret"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # ===== DeepSeek LLM（见 ADR-0004 / 阶段4 Agent 编排）=====
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_embedding_model: str = "deepseek-embed"

    # ===== 本地模型（RAG 向量检索，阶段5；模型已由环境预下载，见 BAAI/bge-*）=====
    local_models_dir: str = ""

    # ===== 向量库 Chroma（见 ADR-0003）=====
    chroma_persist_dir: str = str(BACKEND_ROOT / "chroma_data")

    # ===== 存储 =====
    storage_root: str = str(BACKEND_ROOT / "storage")

    # ===== 日志 =====
    log_level: str = "INFO"
    log_dir: str = str(BACKEND_ROOT / "logs")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """异步 MySQL 连接串（asyncmy），密码做 URL 编码避免特殊字符破坏 DSN。

        allow_public_key_retrieval=true：兼容 MySQL 8 默认的 caching_sha2_password
        认证插件在非 TLS 本地连接下的公钥检索要求（生产应走 TLS 而非此参数）。
        """
        pwd = urllib.parse.quote_plus(self.mysql_password)
        return (
            f"mysql+asyncmy://{self.mysql_user}:{pwd}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            f"?charset={self.mysql_charset}&allow_public_key_retrieval=true"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url_sync(self) -> str:
        """Alembic 离线生成迁移时使用的同步连接串（PyMySQL 驱动）。"""
        pwd = urllib.parse.quote_plus(self.mysql_password)
        return (
            f"mysql+pymysql://{self.mysql_user}:{pwd}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            f"?charset={self.mysql_charset}&allow_public_key_retrieval=true"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "prod"


@lru_cache
def get_settings() -> Settings:
    """单例配置，避免重复读取 .env。"""
    return Settings()


settings: Settings = get_settings()
