"""Learning analytics for instructors (their courses) and administrators."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.deps import AdminUser, DbSession, SettingsDep, StaffUser, require_roles
from app.api.responses import error_responses
from app.core.time import utcnow
from app.models.user import UserRole
from app.schemas.analytics import CourseAnalytics, Heatmap, Overview
from app.services import analytics

router = APIRouter(
    prefix="/analytics",
    tags=["analytics"],
    dependencies=[Depends(require_roles(UserRole.INSTRUCTOR, UserRole.ADMIN))],
    responses=error_responses(401, 403),
)


@router.get("/overview", summary="Platform indicators (administrators)")
async def overview(_admin: AdminUser, db: DbSession) -> Overview:
    return await analytics.overview(db)


@router.get(
    "/courses/{course_id}", summary="Indicators of one course", responses=error_responses(404)
)
async def course(course_id: uuid.UUID, user: StaffUser, db: DbSession) -> CourseAnalytics:
    return await analytics.course_analytics(db, user, course_id)


@router.get(
    "/lessons/{lesson_id}/heatmap",
    summary="How many learners watched each part of a video",
    responses=error_responses(404, 422),
)
async def heatmap(
    lesson_id: uuid.UUID,
    user: StaffUser,
    db: DbSession,
    buckets: Annotated[int, Query(ge=5, le=500)] = 50,
) -> Heatmap:
    return await analytics.video_heatmap(db, user, lesson_id, buckets=buckets)


@router.get(
    "/events.csv",
    summary="Export events as CSV, learners pseudonymised",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}, **error_responses(404, 422)},
)
async def export_events(
    user: StaffUser,
    db: DbSession,
    settings: SettingsDep,
    course_id: uuid.UUID | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> StreamingResponse:
    """Instructors must name one of their courses; administrators may export all.

    The file is fully written before the response starts, so the database
    session is no longer needed while it is sent.
    """
    file = await analytics.export_events(
        db, settings, user, course_id=course_id, since=since, until=until
    )
    name = f"activite-{utcnow():%Y%m%d-%H%M}.csv"
    return StreamingResponse(
        analytics.iter_file(file),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
