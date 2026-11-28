"""Shared test fixtures.

Strategy:

1. Before the application is imported, point the settings at a dedicated
   database (``POSTGRES_TEST_DB``, default ``lms_test``) so tests can never
   touch development data.
2. Once per test session, recreate that database and apply the real Alembic
   migrations. This also tests the migrations themselves.
3. Each test runs inside a transaction that is rolled back at the end, so
   tests are isolated and need no cleanup code. Application code may call
   ``commit()``: the session is configured to turn commits into savepoints.
4. Requests go through ``httpx.AsyncClient`` with ``ASGITransport``: real
   routing, dependencies and exception handlers, but no network or server.
"""

from __future__ import annotations

import os
import socket


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


# --- 1. Environment, set before any ``app`` import --------------------------
os.environ["APP_ENV"] = "test"
os.environ["POSTGRES_DB"] = os.environ.get("POSTGRES_TEST_DB", "lms_test")
# Object storage: an in-process S3 emulator (moto), started below.
S3_PORT = _free_port()
os.environ["S3_ENDPOINT_URL"] = f"http://127.0.0.1:{S3_PORT}"
os.environ["S3_PUBLIC_ENDPOINT_URL"] = ""
os.environ["S3_ACCESS_KEY"] = "test-key"
os.environ["S3_SECRET_KEY"] = "test-secret"
os.environ["S3_BUCKET"] = "lms-test-media"

from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

import boto3
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from psycopg import sql
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.cookies import CSRF_HEADER
from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.email import MemoryMailer
from app.core.storage import S3Storage
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Run async tests on asyncio (AnyIO's pytest plugin ships with httpx)."""
    return "asyncio"


@pytest.fixture(scope="session")
def settings() -> Settings:
    get_settings.cache_clear()
    settings = get_settings()
    # Safety net: this fixture drops the database, so insist on a test name.
    assert settings.postgres_db.endswith("_test"), "refusing to use a non-test database"
    return settings


def _libpq_url(settings: Settings, database: str) -> str:
    """Plain ``postgresql://`` URL for psycopg (without SQLAlchemy's driver suffix)."""
    url = settings.database_url(database=database).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


# --- 2. Fresh, migrated test database --------------------------------------


@pytest.fixture(scope="session")
def migrated_database(settings: Settings) -> Iterator[str]:
    name = settings.postgres_db
    admin_url = _libpq_url(settings, "postgres")
    with psycopg.connect(admin_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = settings.database_url()
    config.attributes["skip_logging"] = True  # keep pytest's log capture intact
    command.upgrade(config, "head")
    yield name


@pytest.fixture(scope="session")
async def engine(settings: Settings, migrated_database: str) -> AsyncIterator[AsyncEngine]:
    # NullPool: no connection survives between tests or event loops.
    engine = create_async_engine(settings.database_url(), poolclass=NullPool)
    yield engine
    await engine.dispose()


# --- 3. One rolled-back transaction per test -------------------------------


@pytest.fixture
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            autoflush=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


# --- 4. Object storage ---------------------------------------------------


@pytest.fixture(scope="session")
def s3_server(settings: Settings) -> Iterator[str]:
    """moto's S3 emulator on a real local port, once per test session.

    The application talks to it with its real boto3 code over HTTP, and the
    tests upload with presigned forms exactly like a browser.
    """
    from moto.server import ThreadedMotoServer

    server = ThreadedMotoServer(ip_address="127.0.0.1", port=S3_PORT, verbose=False)
    server.start()
    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id="test-key",
        aws_secret_access_key="test-secret",
        region_name=settings.s3_region,
    )
    client.create_bucket(Bucket=settings.s3_bucket)
    yield settings.s3_endpoint_url
    server.stop()


@pytest.fixture
def storage(settings: Settings, s3_server: str) -> Iterator[S3Storage]:
    """The real storage adapter; the bucket is emptied after each test."""
    yield S3Storage(settings)
    client = boto3.client(
        "s3",
        endpoint_url=s3_server,
        aws_access_key_id="test-key",
        aws_secret_access_key="test-secret",
        region_name=settings.s3_region,
    )
    for item in client.list_objects_v2(Bucket=settings.s3_bucket).get("Contents", []):
        client.delete_object(Bucket=settings.s3_bucket, Key=item["Key"])


# --- 5. Application and HTTP client ----------------------------------------


@pytest.fixture
def mailer() -> MemoryMailer:
    """Captures every e-mail the application sends during a test."""
    return MemoryMailer()


@pytest.fixture
def app(
    settings: Settings, db_session: AsyncSession, mailer: MemoryMailer, storage: S3Storage
) -> Iterator[FastAPI]:
    application = create_app(settings)
    application.state.mailer = mailer
    application.state.storage = storage

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    application.dependency_overrides[get_db] = override_get_db
    yield application
    application.dependency_overrides.clear()


ClientFactory = Callable[[], AbstractAsyncContextManager[AsyncClient]]


@pytest.fixture
def client_factory(app: FastAPI) -> ClientFactory:
    """Open independent "browsers": each has its own cookie jar.

    Each client fetches a CSRF token first and sends it on every request,
    as the React application will do.
    """

    @asynccontextmanager
    async def open_client() -> AsyncIterator[AsyncClient]:
        # raise_app_exceptions=False: let the 500 handler answer, as in production.
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            token = (await http.get("/api/auth/csrf")).json()["csrf_token"]
            http.headers[CSRF_HEADER] = token
            yield http

    return open_client


@pytest.fixture
async def client(client_factory: ClientFactory) -> AsyncIterator[AsyncClient]:
    async with client_factory() as http:
        yield http
