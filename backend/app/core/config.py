from functools import lru_cache
from pathlib import Path
from typing import Literal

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
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # In-app scheduler (off by default locally; enable on the dedicated
    # scheduler process — see docs/ARCHITECTURE.md deploy section).
    scheduler_enabled: bool = False
    scheduler_interval_seconds: int = 60
    sms_webhook_key: str = ""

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
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def agents_specs_dir(self) -> Path:
        return REPO_ROOT / "agents_specs"


@lru_cache
def get_settings() -> Settings:
    return Settings()
