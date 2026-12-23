"""Application factory.

Run in development (from ``backend/``)::

    uv run uvicorn app.main:create_app --factory --reload

A factory function (instead of a module-level ``app`` object) means nothing
is configured at import time. Tests and scripts can build an application with
their own settings, and importing a module never opens a database pool.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.deps import Limiters
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.database import Database
from app.core.email import SmtpMailer
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import SlidingWindowLimiter
from app.core.storage import S3Storage
from app.recommenders import semantic

API_DESCRIPTION = """
API du système de gestion de l’apprentissage (LMS).

All responses that represent errors share the body
`{"detail": "<French message>", "code": "<stable code>"}`.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure a FastAPI application."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    # The engine connects lazily: creating it here opens no connection yet.
    database = Database(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await database.dispose()  # close pooled connections on shutdown

    app = FastAPI(
        title="LMS API",
        version="0.1.0",
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )
    # Everything the application owns lives on app.state, set in one place.
    # Tests replace individual pieces (e.g. a MemoryMailer) after creation.
    app.state.settings = settings
    app.state.database = database
    app.state.mailer = SmtpMailer(settings)
    app.state.storage = S3Storage(settings)  # no connection until first use
    window = settings.login_window_minutes * 60
    app.state.limiters = Limiters(
        login=SlidingWindowLimiter(settings.login_max_attempts, window),
        password_reset=SlidingWindowLimiter(settings.password_reset_max_requests, window),
    )

    # The embedding model is loaded only when an administrator prepares it.
    semantic.configure(
        settings.embedding_model, settings.embedding_revision, settings.embedding_threads
    )

    install_exception_handlers(app)
    app.include_router(api_router)
    return app
