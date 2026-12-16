from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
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
    # Managed Postgres (e.g. Supabase) requires TLS.
    db_ssl: bool = False
    # Set to 0 behind a transaction-mode pooler (PgBouncer/Supavisor :6543), which
    # cannot keep asyncpg prepared statements. Leave unset for direct/session mode.
    db_statement_cache_size: int | None = None

    # Redis (optional). Empty disables it; the API keeps working (fail-open).
    redis_url: str = "redis://localhost:6379/0"

    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Integrations (optional in foundation)
    # --- WhatsApp reminders ---
    # "none": disabled. "embedded": the API process itself holds a WhatsApp Web session
    # (unofficial protocol via neonize/whatsmeow), stored in PostgreSQL schema below.
    whatsapp_provider: Literal["none", "embedded", "evolution"] = "none"
    # Private schema (never exposed by Supabase's Data API) for the session keys.
    whatsapp_session_schema: str = Field(default="whatsapp_session", pattern=r"^[a-z_][a-z0-9_]{0,62}$")
    # Minimum gap between two outgoing messages (reduces the risk of the number being banned).
    whatsapp_min_send_interval_seconds: float = Field(default=4.0, ge=0, le=120)
    whatsapp_verification_max_per_hour: int = Field(default=3, ge=1, le=20)
    # Comma-separated e-mails allowed to pair/unpair the platform WhatsApp number.
    platform_admin_emails: str = ""
    # Public sign-up ("Criar espaço de trabalho"). Unset = closed in production, open elsewhere.
    # Invitations always work. Set PUBLIC_SIGNUP=true on Render to reopen it.
    public_signup: bool | None = None
    evolution_api_url: str = ""
    evolution_api_key: str = ""
    evolution_instance_name: str = ""

    ai_provider: Literal["none", "anthropic"] = "none"
    ai_api_key: str = ""
    ai_model: str = "claude-opus-5-5"

    storage_provider: Literal["local", "r2"] = "local"
    # Private directory for uploaded originals. Never served by any HTTP route.
    storage_local_root: str = "var/storage"
    # Cloudflare R2 (S3-compatible) — private bucket, no public access.
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""

    # Background processing triggers (free-tier hosting without separate workers):
    # - inline: after an import write, process pending jobs AFTER the response is sent;
    # - cron: an external scheduler calls POST /internal/tick with this secret.
    import_inline_processing: bool = False
    cron_secret: str = ""

    # --- Transactional e-mail (password reset) ---
    # "none": nothing is sent (in development the reset link is logged instead).
    email_provider: Literal["none", "smtp", "resend"] = "none"
    email_from: str = ""  # e.g. "PULSE <no-reply@seudominio.com>" or the SMTP account
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_ssl: bool = False  # True for implicit TLS (port 465); False uses STARTTLS
    resend_api_key: str = ""
    # Public URL of the web app, used to build links sent by e-mail.
    frontend_url: str = "http://localhost:5173"
    password_reset_token_minutes: int = Field(default=30, ge=5, le=1440)
    password_reset_max_per_hour: int = Field(default=3, ge=1, le=20)

    # --- Attachments (tasks, comments, projects) ---
    attachment_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)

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

    # --- Automatic capture (Gmail, Google Drive, Google Agenda, meetings) ---
    # OAuth client ("Web application") from Google Cloud Console. Empty disables Google capture.
    google_client_id: str = ""
    google_client_secret: str = ""
    # Must be listed in the OAuth client and served from the FRONTEND domain (Worker proxy), so the
    # session cookie reaches the callback, e.g. https://pulse.<sub>.workers.dev/api/v1/capture/google/callback
    google_oauth_redirect_uri: str = ""
    # Public HTTPS address of THIS API (Google only delivers push notifications to HTTPS).
    # Empty: no push channels, the tick polls the sources instead (every minute).
    public_api_url: str = ""
    # Gmail real-time needs a Pub/Sub topic ("projects/<id>/topics/<name>") whose push
    # subscription calls /webhooks/google/gmail?token=<GOOGLE_PUBSUB_VERIFICATION_TOKEN>.
    google_pubsub_topic: str = ""
    google_pubsub_verification_token: str = ""
    # Optional dedicated key (Fernet, urlsafe base64 32 bytes) for the stored Google tokens.
    # Empty: derived from SECRET_KEY (rotating SECRET_KEY then requires reconnecting Google).
    capture_encryption_key: str = ""
    # Safety net: even with push channels active, re-sync every N minutes (missed notifications).
    capture_safety_poll_minutes: int = Field(default=15, ge=1, le=1440)
    capture_max_events_per_sync: int = Field(default=50, ge=1, le=500)

    @property
    def google_capture_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.google_oauth_redirect_uri)

    @property
    def capture_push_enabled(self) -> bool:
        return self.public_api_url.startswith("https://")

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """Accept provider URLs (postgres://, postgresql://) and force the asyncpg driver."""
        # Dashboards with multi-line inputs can append a newline/space: never part of a URL.
        value = value.strip()
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                value = "postgresql+asyncpg://" + value[len(prefix):]
                break
        # asyncpg does not understand libpq's sslmode query parameter; TLS is set via DB_SSL.
        if "?" in value:
            base, _, query = value.partition("?")
            params = [p for p in query.split("&") if p and not p.lower().startswith("sslmode=")]
            value = base + ("?" + "&".join(params) if params else "")
        return value

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.app_env == "production":
            if self.secret_key.startswith("dev-only") or self.secret_key.startswith("change-me"):
                raise ValueError("SECRET_KEY must be set to a strong random value in production.")
            if self.storage_provider == "r2" and not all(
                (self.r2_account_id, self.r2_access_key_id, self.r2_secret_access_key, self.r2_bucket)
            ):
                raise ValueError("R2 storage requires R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET.")
        return self

    def asyncpg_connect_args(self) -> dict:
        args: dict = {}
        if self.database_url.startswith("postgresql+asyncpg") and self.db_ssl:
            args["ssl"] = "require"
        if self.db_statement_cache_size is not None:
            args["statement_cache_size"] = self.db_statement_cache_size
        return args

    def signup_open(self) -> bool:
        return self.public_signup if self.public_signup is not None else self.app_env != "production"

    def is_platform_admin(self, email: str) -> bool:
        allowed = {e.strip().lower() for e in self.platform_admin_emails.split(",") if e.strip()}
        return email.strip().lower() in allowed

    def whatsapp_session_dsn(self) -> str:
        """libpq/pgx URL for the WhatsApp session store, pinned to its private schema."""
        url = self.database_url
        for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
            if url.startswith(prefix):
                url = "postgres://" + url[len(prefix):]
                break
        params = [f"search_path={self.whatsapp_session_schema}"]
        params.insert(0, "sslmode=require" if self.db_ssl else "sslmode=disable")
        return url + ("&" if "?" in url else "?") + "&".join(params)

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

