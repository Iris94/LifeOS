from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["debug", "production"] = "debug"
    database_url: str = Field(
        default="postgresql+asyncpg://lifeos:lifeos@localhost:5432/lifeos"
    )
    fernet_key: str = ""
    owner_user_id: str = ""
    # Supabase Auth (single owner). supabase_url is derived from DATABASE_URL
    # when empty (pooler username postgres.<ref>). supabase_jwt_secret is only
    # for legacy HS256 projects; current projects verify via the JWKS endpoint.
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    # Explicit on/off. Unset: enforced in production, or whenever a Supabase
    # URL is configured/derivable; open only for plain local dev and tests.
    auth_required: bool | None = None
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # In-app scheduler (off by default locally; enable on the dedicated
    # scheduler process — see docs/ARCHITECTURE.md deploy section).
    scheduler_enabled: bool = False
    scheduler_interval_seconds: int = 60
    sms_webhook_key: str = ""
    # Separate key MacroDroid sends as X-API-Key to POST /api/webhooks/car-location,
    # so the phone-automation key can be rotated without touching SMS ingestion.
    car_webhook_key: str = ""

    @field_validator("auth_required", mode="before")
    @classmethod
    def _empty_auth_required_is_unset(cls, value: object) -> object:
        # An empty AUTH_REQUIRED= line in .env means "auto", not a parse error.
        return None if value == "" else value

    @field_validator("database_url", mode="before")
    @classmethod
    def _ensure_asyncpg_driver(cls, value: object) -> object:
        # Supabase connection strings use the plain postgresql:// scheme;
        # our runtime is async-only, so normalise to the asyncpg driver.
        if isinstance(value, str):
            for prefix in ("postgresql://", "postgres://"):
                if value.startswith(prefix):
                    return "postgresql+asyncpg://" + value.removeprefix(prefix)
        return value

    @property
    def effective_supabase_url(self) -> str:
        if self.supabase_url.strip():
            return self.supabase_url.strip().rstrip("/")
        username = urlparse(self.database_url).username or ""
        if username.startswith("postgres."):
            ref = username.removeprefix("postgres.")
            if ref:
                return f"https://{ref}.supabase.co"
        return ""

    @property
    def auth_enforced(self) -> bool:
        if self.auth_required is not None:
            return self.auth_required
        if self.app_env == "production":
            return True
        return bool(self.effective_supabase_url or self.supabase_jwt_secret)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def agents_specs_dir(self) -> Path:
        return REPO_ROOT / "agents_specs"


@lru_cache
def get_settings() -> Settings:
    return Settings()
