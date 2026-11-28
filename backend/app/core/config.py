"""Typed application settings.

All configuration comes from environment variables, optionally loaded from
the repository-level ``.env`` file. ``pydantic-settings`` validates and
converts every value at start-up, so a missing or malformed variable stops
the application immediately with a clear error instead of failing later in
the middle of a request.

Resolution order (highest priority first):

1. real environment variables (used in production and in tests);
2. the ``.env`` file at the repository root (convenient in development);
3. the defaults declared below.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# backend/app/core/config.py -> parents[3] is the repository root.
# Using an absolute path means the .env file is found whatever the current
# working directory is (repository root, backend/, or a test runner).
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class Environment(StrEnum):
    """Deployment environment; controls debug-oriented behaviour."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Every setting the backend reads. Field names map to upper-case variables."""

    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds variables meant for Docker Compose
    )

    # --- Application -------------------------------------------------------
    app_env: Environment = Environment.DEVELOPMENT
    app_name: str = "Plateforme d’apprentissage"
    log_level: str = "INFO"

    # --- PostgreSQL ---------------------------------------------------------
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "lms"
    postgres_password: SecretStr
    postgres_db: str = "lms"
    postgres_test_db: str = "lms_test"
    database_echo: bool = False  # log every SQL statement (debugging only)

    def database_url(self, *, database: str | None = None) -> URL:
        """Build the SQLAlchemy URL for the async psycopg driver.

        ``URL.create`` escapes special characters in the password, which a
        hand-written f-string would not do.
        """
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=database or self.postgres_db,
        )

    @property
    def is_production(self) -> bool:
        return self.app_env is Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once on first use.

    Routes and services receive settings through this function, never through
    module-level ``os.getenv`` calls, so tests can clear the cache and inject
    their own environment.
    """
    return Settings()  # required values (e.g. POSTGRES_PASSWORD) come from the environment
