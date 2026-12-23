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
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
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


DEV_PSEUDONYM_KEY = "dev-only-pseudonym-key"


class Settings(BaseSettings):
    """Every setting the backend reads. Field names map to upper-case variables."""

    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds variables meant for Docker Compose
        # A configuration error must not print the raw values (passwords,
        # keys) into the logs.
        hide_input_in_errors=True,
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

    # --- Web front end -----------------------------------------------------------
    #: Public address of the React application. Used to build links in e-mails
    #: (never derived from request headers, which a client can forge) and as
    #: the trusted origin for CSRF checks.
    frontend_url: str = "http://localhost:5173"

    # --- Sessions and cookies (names are constants in app/api/cookies.py) ----
    session_lifetime_hours: int = Field(default=24 * 7, ge=1, le=24 * 90)
    #: Send cookies over HTTPS only. Always on in production (see property).
    cookie_secure: bool = False

    # --- Passwords and account recovery --------------------------------------
    password_reset_lifetime_minutes: int = Field(default=60, ge=5, le=24 * 60)
    #: Failed logins allowed per e-mail address and per IP inside the window.
    login_max_attempts: int = Field(default=5, ge=1)
    login_window_minutes: int = Field(default=15, ge=1)
    #: Password-reset requests allowed per e-mail address and per IP.
    password_reset_max_requests: int = Field(default=3, ge=1)

    # --- Outgoing e-mail (Mailpit in development) ----------------------------
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_start_tls: bool = False  # STARTTLS upgrade (port 587 with real providers)
    smtp_use_tls: bool = False  # implicit TLS (port 465)
    mail_from: str = "Plateforme d’apprentissage <no-reply@lms.local>"

    # --- Object storage (MinIO in development, any S3 service in production) --
    #: Address the *backend* uses to reach the S3 API.
    s3_endpoint_url: str = "http://localhost:9000"
    #: Address *browsers* use, written into presigned URLs. Empty means the
    #: same as ``s3_endpoint_url`` (true in development: both are localhost).
    s3_public_endpoint_url: str = ""
    #: The backend's own restricted key, created by `make storage-setup`.
    #: Never MinIO's root credentials.
    s3_access_key: str = "lms-api"
    s3_secret_key: SecretStr = SecretStr("")
    s3_bucket: str = "lms-media"
    s3_region: str = "us-east-1"

    # --- Media uploads ---------------------------------------------------------
    media_max_video_mb: int = Field(default=1024, ge=1)
    media_max_document_mb: int = Field(default=50, ge=1)
    #: Lifetime of an upload form. Short: it is used immediately.
    media_upload_url_minutes: int = Field(default=15, ge=1, le=60)
    #: Lifetime of a playback or download link. A video player keeps
    #: requesting byte ranges, so this must exceed a typical viewing session;
    #: the front end asks for a fresh link when one expires.
    media_download_url_minutes: int = Field(default=120, ge=1, le=24 * 60)

    # --- Activity tracking and analytics ------------------------------------------
    #: Raw events older than this are deleted by `make events-purge`.
    event_retention_days: int = Field(default=365, ge=30)
    #: Share of a video to watch for the lesson to complete by itself.
    video_completion_ratio: float = Field(default=0.9, gt=0, le=1)
    #: Opening the same lesson again within this delay is one view, not two.
    lesson_view_window_minutes: int = Field(default=30, ge=1)
    #: Key of the pseudonyms in exported data (HMAC). Changing it breaks the
    #: link between exports; keep it secret: with it, pseudonyms can be
    #: matched back to accounts.
    analytics_pseudonym_key: SecretStr = SecretStr(DEV_PSEUDONYM_KEY)

    # --- Recommender systems --------------------------------------------------------
    #: Sentence Transformers model of the embedding algorithms (optional
    #: dependency, `make install-semantic`). Multilingual, 384 dimensions.
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    #: Exact model revision (a Hugging Face commit), so results are reproducible.
    embedding_revision: str = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
    #: CPU threads given to the model.
    embedding_threads: int = Field(default=2, ge=1, le=16)

    # --- Administrator bootstrap (used by `make admin`) -----------------------
    admin_email: str | None = None
    admin_password: SecretStr | None = None
    admin_display_name: str = "Administrateur"

    @model_validator(mode="after")
    def _no_development_secrets_in_production(self) -> Settings:
        if self.is_production and (
            self.analytics_pseudonym_key.get_secret_value() == DEV_PSEUDONYM_KEY
        ):
            raise ValueError("ANALYTICS_PSEUDONYM_KEY must be set to a secret value in production")
        return self

    @property
    def s3_browser_endpoint_url(self) -> str:
        return self.s3_public_endpoint_url or self.s3_endpoint_url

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

    @property
    def secure_cookies(self) -> bool:
        """Production always uses Secure cookies, whatever the setting says."""
        return self.cookie_secure or self.is_production

    @property
    def frontend_origin(self) -> str:
        """``scheme://host[:port]`` of the front end, for Origin checks."""
        parts = urlsplit(self.frontend_url)
        return f"{parts.scheme}://{parts.netloc}"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once on first use.

    Routes and services receive settings through this function, never through
    module-level ``os.getenv`` calls, so tests can clear the cache and inject
    their own environment.
    """
    return Settings()  # required values (e.g. POSTGRES_PASSWORD) come from the environment
