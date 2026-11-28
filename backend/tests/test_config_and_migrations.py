"""Settings behaviour and the initial migration."""

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Environment, Settings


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
        postgres_password=SecretStr("x"), app_env=Environment.PRODUCTION, _env_file=None
    )
    assert settings.is_production


@pytest.mark.anyio
async def test_extensions_are_installed(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("SELECT extname FROM pg_extension"))
    assert {"citext", "unaccent", "pg_trgm"} <= set(result.scalars())


@pytest.mark.anyio
async def test_database_is_at_latest_revision(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("SELECT version_num FROM alembic_version"))
    assert result.scalar_one() == "0001"
