"""Application configuration and environment validation."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SECRET = "dev-only-change-in-production-minimum-32-chars"


def normalize_database_url(url: str) -> str:
    """Normalize Postgres connection URLs to SQLAlchemy's psycopg3 dialect."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + url[len("postgresql+psycopg2://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/groupbuy_p46"
    secret_key: str = DEFAULT_DEV_SECRET
    cookie_secure: bool = False
    session_max_age_seconds: int = 86400 * 7
    login_rate_limit_max_attempts: int = 5
    login_rate_limit_window_seconds: int = 300

    @property
    def normalized_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def effective_cookie_secure(self) -> bool:
        return self.cookie_secure or self.app_env.lower() == "production"

    def validate_for_startup(self) -> None:
        if self.app_env.lower() == "production":
            if self.secret_key == DEFAULT_DEV_SECRET or len(self.secret_key) < 32:
                raise RuntimeError(
                    "SECRET_KEY must be overridden with >= 32 characters in production."
                )


@lru_cache
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
