"""Async database engine, session factory and request-scoped sessions.

One engine (a pool of connections) exists per process. Each HTTP request
receives its own :class:`AsyncSession` through the :func:`get_db` dependency.
The session is closed automatically when the request finishes, even if the
route raised an exception.

Transactions are explicit: services call ``await session.commit()`` when a
unit of work is complete. A session that is closed without a commit rolls
back, so a failing request never leaves half-written data.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def create_engine(settings: Settings, *, database: str | None = None) -> AsyncEngine:
    """Create the async engine for the configured PostgreSQL database.

    ``pool_pre_ping`` checks a pooled connection before using it, so the API
    recovers transparently after PostgreSQL restarts.
    """
    return create_async_engine(
        settings.database_url(database=database),
        echo=settings.database_echo,
        pool_pre_ping=True,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory bound to ``engine``.

    ``expire_on_commit=False`` keeps loaded attributes usable after a commit.
    Async SQLAlchemy cannot lazy-load expired attributes, so without this
    setting, reading ``user.email`` after ``commit()`` would fail.
    """
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


class Database:
    """Owns the engine and session factory for the application's lifetime.

    The FastAPI app creates one instance in its lifespan and stores it on
    ``app.state``; tests can build another pointing at the test database.
    """

    def __init__(self, settings: Settings, *, database: str | None = None) -> None:
        self.engine = create_engine(settings, database=database)
        self.session_factory = create_session_factory(self.engine)

    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield one session; used by the :func:`app.api.deps.get_db` dependency."""
        async with self.session_factory() as session:
            yield session

    async def dispose(self) -> None:
        """Close every pooled connection (called on application shutdown)."""
        await self.engine.dispose()
