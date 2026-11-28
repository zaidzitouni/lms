"""Reusable FastAPI dependencies.

Routes declare what they need with these ``Annotated`` aliases instead of
building it themselves:

.. code-block:: python

    @router.get("/things")
    async def list_things(db: DbSession, settings: SettingsDep) -> ...:
        ...

Tests replace a dependency with ``app.dependency_overrides[get_db] = ...``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import Database


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Provide one database session per request, closed when it finishes."""
    database: Database = request.app.state.database
    async with database.session_factory() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
