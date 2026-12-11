from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root is <repo>/backend/app/core/config.py -> parents[3]
ROOT_DIR = Path(__file__).resolve().parents[3]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_ENV: str = "development"
    APP_NAME: str = "智能商贸提单助手"
    API_V1_PREFIX: str = "/api/v1"

    # Database
    POSTGRES_USER: str = "trade_admin"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = "trade_order_copilot"
    POSTGRES_HOST: str = "127.0.0.1"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str = "postgresql+asyncpg://trade_admin@127.0.0.1:5432/trade_order_copilot"

    # Redis & Celery
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_BROKER_URL: str = "redis://127.0.0.1:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://127.0.0.1:6379/2"
    CELERY_TASK_ALWAYS_EAGER: bool = True

    # MinIO
    MINIO_ENDPOINT: str = "127.0.0.1:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = "trade-docs"
    MINIO_SECURE: bool = False

    # JWT & Auth
    JWT_SECRET_KEY: str = "dev-placeholder-do-not-use-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    AUTH_PROVIDER: str = "local"
    OIDC_ISSUER_URL: str = ""
    OIDC_CLIENT_ID: str = ""
    OIDC_AUDIENCE: str = ""

    # AI / MinerU / LLM / VLM
    MOCK_AI_MODE: bool = True
    MINERU_API_URL: str = "https://mineru.net/api/v4"
    MINERU_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "deepseek-chat"
    VLM_BASE_URL: Optional[str] = None
    VLM_API_KEY: Optional[str] = None
    VLM_MODEL: Optional[str] = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
