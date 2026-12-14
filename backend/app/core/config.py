"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = (BACKEND_ROOT / "aifood_dev.db").as_posix()
WEAK_JWT_MARKERS = ("dev-", "change-in-prod", "change_me", "shiyoufang", "secret")


class Settings(BaseSettings):
    """Runtime configuration for 「食知方」 FastAPI backend."""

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

    # CORS whitelist (comma-separated origins, e.g. "https://servicewechat.com,https://api.shizhifang.cn")
    CORS_ALLOWED_ORIGINS: str = ""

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
    def is_production_like(self) -> bool:
        return self.APP_ENV.strip().lower() in {"staging", "prod", "production"}

    @property
    def parsed_cors_origins(self) -> list[str]:
        origins: list[str] = []
        for raw in (self.CORS_ALLOWED_ORIGINS or "").split(","):
            item = raw.strip().rstrip("/")
            if item:
                origins.append(item)
        return origins

    @property
    def cors_config(self) -> tuple[list[str], bool]:
        """Return `(allow_origins, allow_credentials)` avoiding insecure `*` + credentials pairing."""
        origins = self.parsed_cors_origins
        if origins and "*" not in origins:
            return origins, True
        if not self.is_production_like:
            return ["*"], False
        return ["https://servicewechat.com"], False

    def validate_production_security(self) -> None:
        """Fail fast on startup if staging/production runs with unsafe dev defaults."""
        if not self.is_production_like:
            return

        errors: list[str] = []
        secret = (self.JWT_SECRET_KEY or "").strip()
        secret_lower = secret.lower()
        if len(secret) < 32 or any(marker in secret_lower for marker in WEAK_JWT_MARKERS):
            errors.append("JWT_SECRET_KEY 长度必须 ≥32 位且不能包含开发/占位弱密钥字样")
        if self.APP_DEBUG:
            errors.append("生产/预发环境禁止开启 APP_DEBUG=true")
        if self.ALLOW_DEV_WX_LOGIN:
            errors.append("生产/预发环境必须关闭 ALLOW_DEV_WX_LOGIN=false")
        if not self.WECHAT_APP_ID.strip() or not self.WECHAT_APP_SECRET.strip():
            errors.append("生产/预发环境必须配置 WECHAT_APP_ID 与 WECHAT_APP_SECRET")
        if "*" in self.parsed_cors_origins:
            errors.append("生产/预发环境 CORS_ALLOWED_ORIGINS 不允许使用通配符 '*'")

        if errors:
            raise RuntimeError("生产安全配置校验失败: " + "；".join(errors))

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
