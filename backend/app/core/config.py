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
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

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

    ai_provider: Literal["none", "anthropic"] = "none"
    ai_api_key: str = ""
    ai_model: str = "claude-opus-5-5"

    storage_provider: Literal["local"] = "local"
    # Private directory for uploaded originals. Never served by any HTTP route.
    storage_local_root: str = "var/storage"

    # --- Smart Import (Phase 05) ---
    # External AI only receives document content when ALL are true:
    # ai_provider != "none", ai_api_key set, and import_ai_external_enabled.
    import_ai_external_enabled: bool = False
    import_ai_timeout_seconds: int = Field(default=90, ge=5, le=600)
    import_ai_max_input_chars: int = Field(default=60_000, ge=1_000)

    import_max_file_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    import_max_text_chars: int = Field(default=50_000, ge=100)
    import_max_rows: int = Field(default=5_000, ge=1)
    import_max_columns: int = Field(default=100, ge=1)
    import_max_sheets: int = Field(default=50, ge=1)
    import_max_items: int = Field(default=500, ge=1)
    import_max_pdf_pages: int = Field(default=100, ge=1)
    import_max_extracted_chars: int = Field(default=300_000, ge=1_000)
    import_xlsx_max_uncompressed_bytes: int = Field(default=100 * 1024 * 1024, ge=1024)
    import_xlsx_max_compression_ratio: int = Field(default=200, ge=10)
    import_xlsx_max_zip_entries: int = Field(default=2_000, ge=10)

    import_rate_limit_per_hour: int = Field(default=30, ge=1)
    import_max_active_jobs_per_user: int = Field(default=5, ge=1)
    import_max_attempts: int = Field(default=3, ge=1, le=10)

    # Retention policy (see docs/IMPORT-RETENTION.md)
    import_file_retention_hours: int = Field(default=24, ge=1)
    import_data_retention_days: int = Field(default=7, ge=1)
    import_history_retention_days: int = Field(default=90, ge=1)

    import_worker_poll_seconds: int = Field(default=3, ge=1)

    @property
    def import_external_ai_active(self) -> bool:
        return (
            self.ai_provider != "none"
            and bool(self.ai_api_key)
            and self.import_ai_external_enabled
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

