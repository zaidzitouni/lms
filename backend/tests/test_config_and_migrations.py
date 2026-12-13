"""Settings behaviour and the initial migration."""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import SecretStr, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Environment, Settings

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_database_url_escapes_special_characters() -> None:
    # Explicit values override anything set in the environment by conftest.
    settings = Settings(
        postgres_password=SecretStr("p@ss:w/rd#1"),
        postgres_user="lms",
        postgres_host="localhost",
        postgres_port=5432,
        postgres_db="lms",
        _env_file=None,
    )
    rendered = settings.database_url().render_as_string(hide_password=False)
    assert rendered == "postgresql+psycopg://lms:p%40ss%3Aw%2Frd%231@localhost:5432/lms"


def test_password_is_never_printed() -> None:
    settings = Settings(postgres_password=SecretStr("top-secret"), _env_file=None)
    assert "top-secret" not in repr(settings)
    assert "top-secret" not in str(settings.database_url())  # SQLAlchemy masks it too


def test_production_flag() -> None:
    settings = Settings(
        postgres_password=SecretStr("x"),
        app_env=Environment.PRODUCTION,
        analytics_pseudonym_key=SecretStr("a-real-secret"),
        _env_file=None,
    )
    assert settings.is_production


def test_production_refuses_the_development_pseudonym_key() -> None:
    with pytest.raises(ValidationError, match="ANALYTICS_PSEUDONYM_KEY") as caught:
        Settings(postgres_password=SecretStr("x"), app_env=Environment.PRODUCTION, _env_file=None)
    # The error must not echo configuration values (passwords) into logs.
    assert "input_value" not in str(caught.value)


@pytest.mark.anyio
async def test_extensions_are_installed(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("SELECT extname FROM pg_extension"))
    assert {"citext", "unaccent", "pg_trgm"} <= set(result.scalars())


@pytest.mark.anyio
async def test_database_is_at_latest_revision(db_session: AsyncSession) -> None:
    script = ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini")))
    result = await db_session.execute(text("SELECT version_num FROM alembic_version"))
    assert result.scalar_one() == script.get_current_head()
