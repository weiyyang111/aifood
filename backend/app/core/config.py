"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = (BACKEND_ROOT / "aifood_dev.db").as_posix()


class Settings(BaseSettings):
    """Runtime configuration for 「食有方」 FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    # Database: SQLite async default for zero-friction local dev/CI; PostgreSQL+asyncpg in production
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_PATH}"

    # Redis cache / rate-limit
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_REQUIRED: bool = False

    # WeChat MiniProgram
    WECHAT_APP_ID: str = ""
    WECHAT_APP_SECRET: str = ""
    ALLOW_DEV_WX_LOGIN: bool = True

    # JWT Security
    JWT_SECRET_KEY: str = "dev-shiyoufang-secret-change-in-prod-32bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 10080  # 7 days (604800 seconds)

    # LLM / Embedding Gateway
    LLM_API_KEY: str = ""
    LLM_API_KEY_ENV: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = "deepseek/deepseek-v4-flash"
    LLM_TIMEOUT_SECONDS: float = 35.0
    EMBEDDING_MODEL: str = ""

    @property
    def resolved_llm_api_key(self) -> str:
        """Resolve API key from LLM_API_KEY or indirect environment variable name LLM_API_KEY_ENV."""
        direct = self.LLM_API_KEY.strip()
        if direct:
            return direct
        env_name = self.LLM_API_KEY_ENV.strip()
        if env_name:
            return os.getenv(env_name, "").strip()
        return ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


settings = get_settings()
