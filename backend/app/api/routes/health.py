"""Health checks used by developers, reverse proxies and orchestrators.

* ``GET /api/health``       liveness: answers as long as the process runs.
* ``GET /api/health/ready`` readiness: also proves that the database answers
  and that the media bucket is reachable with the backend's credentials.

Keeping them separate matters in production: a database outage should stop
traffic (readiness fails) without making the orchestrator restart healthy
API processes (liveness still succeeds).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession, StorageDep
from app.api.responses import error_responses
from app.core import messages
from app.core.errors import ServiceUnavailableError
from app.schemas.health import LivenessResponse, ReadinessResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", summary="Liveness check")
async def liveness() -> LivenessResponse:
    return LivenessResponse()


@router.get("/ready", summary="Readiness check", responses=error_responses(503))
async def readiness(db: DbSession, storage: StorageDep) -> ReadinessResponse:
    try:
        await db.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as error:
        logger.warning("Readiness check failed: %s", type(error).__name__)
        raise ServiceUnavailableError(messages.DATABASE_UNAVAILABLE) from error
    await storage.check()  # StorageError -> 503 "storage_unavailable"
    return ReadinessResponse()
