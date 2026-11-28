"""Health-check endpoints."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError

from app.api.deps import get_db
from app.core import messages

pytestmark = pytest.mark.anyio


async def test_liveness(client: AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_with_database(client: AsyncClient) -> None:
    response = await client.get("/api/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


async def test_readiness_reports_database_outage_in_french(
    app: FastAPI, client: AsyncClient
) -> None:
    class BrokenSession:
        async def execute(self, *args: object, **kwargs: object) -> None:
            raise OperationalError("SELECT 1", {}, ConnectionRefusedError())

    async def broken_db() -> AsyncIterator[BrokenSession]:
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db
    response = await client.get("/api/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "detail": messages.DATABASE_UNAVAILABLE,
        "code": "service_unavailable",
    }
