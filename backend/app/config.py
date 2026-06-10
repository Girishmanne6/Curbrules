"""Application configuration.

All secrets (e.g. OPENAI_API_KEY) come from the environment / .env file.
Nothing sensitive is ever hardcoded.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root .env (works in docker and local dev)
_ENV_FILES = (
    Path(__file__).resolve().parents[2] / ".env",  # repo root
    Path(__file__).resolve().parents[1] / ".env",  # backend/
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(p) for p in _ENV_FILES],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CurbRules AI"
    environment: str = "dev"

    # Database. Postgres+PostGIS in docker; SQLite fallback for local dev/tests.
    database_url: str = "sqlite:///./curbrules.db"

    # AI extraction
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    # "openai" | "mock" | "auto" (auto = openai if key present, else mock)
    ai_provider: str = "auto"

    # Background jobs: if set, sign extraction runs on an RQ worker.
    redis_url: str | None = None

    # Local timezone for the demo neighborhood
    local_timezone: str = "America/Los_Angeles"

    # Where uploaded sign photos are stored
    media_dir: str = "media"

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql", "postgres"))

    @property
    def resolved_ai_provider(self) -> str:
        if self.ai_provider == "auto":
            return "openai" if self.openai_api_key else "mock"
        return self.ai_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()
