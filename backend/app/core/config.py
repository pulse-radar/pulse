from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "PULSE"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Security — MUST be overridden via environment variable in production
    secret_key: str = Field(
        default="dev-only-insecure-key-override-in-env-min-32-bytes",
        min_length=32,
    )
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Database (PostgreSQL Async)
    database_url: str = "postgresql+asyncpg://pulse:pulse_dev_password@localhost:5432/pulse_db"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Integrations (optional in foundation)
    whatsapp_provider: str = "evolution"
    evolution_api_url: str = ""
    evolution_api_key: str = ""
    evolution_instance_name: str = ""

    ai_provider: str = "none"
    ai_api_key: str = ""

    storage_provider: str = "local"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

