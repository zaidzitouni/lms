"""Public catalogue, course pages and enrolment.

Browsing is open to anonymous visitors (a visitor can discover courses
before creating an account); lesson content requires enrolment.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, OptionalUser
from app.api.responses import error_responses
from app.models.user import LearnerLevel
from app.schemas.common import Limit, Offset, Page
from app.schemas.course import CourseDetail, CourseSummary, EnrollmentResponse
from app.services import catalog, learning

router = APIRouter(prefix="/courses", tags=["catalogue"])

# NB: fixed paths ("/topics", "/slug/...") are declared before "/{course_id}".
# FastAPI tries routes in order, and "/topics" would otherwise be captured by
# "/{course_id}" and rejected as an invalid UUID.


@router.get("", summary="Browse and search the catalogue", responses=error_responses(422))
async def list_courses(
    db: DbSession,
    viewer: OptionalUser,
    q: Annotated[
        str | None,
        Query(
            max_length=200,
            description=(
                "Recherche plein texte (français) : mots, « expression exacte », -exclusion."
            ),
        ),
    ] = None,
    topic: Annotated[str | None, Query(max_length=100)] = None,
    level: LearnerLevel | None = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    sort: catalog.CatalogueSort | None = None,
    offset: Offset = 0,
    limit: Limit = 12,
) -> Page[CourseSummary]:
    filters = catalog.CatalogueFilters(q=q, topic=topic, level=level, tag=tag, sort=sort)
    items, total = await catalog.list_published(
        db, viewer=viewer, filters=filters, offset=offset, limit=limit
    )
    return Page[CourseSummary](items=items, total=total, offset=offset, limit=limit)


@router.get("/topics", summary="Topics of published courses")
async def list_topics(db: DbSession) -> list[str]:
    return await catalog.list_topics(db)


@router.get("/slug/{slug}", summary="Course page by slug", responses=error_responses(404))
async def get_course_by_slug(slug: str, db: DbSession, viewer: OptionalUser) -> CourseDetail:
    return await catalog.course_detail(db, viewer, slug=slug)


@router.get("/{course_id}", summary="Course page", responses=error_responses(404, 422))
async def get_course(course_id: uuid.UUID, db: DbSession, viewer: OptionalUser) -> CourseDetail:
    return await catalog.course_detail(db, viewer, course_id=course_id)


@router.put(
    "/{course_id}/enrollment",
    summary="Enrol in a course (idempotent)",
    responses=error_responses(401, 403, 404, 409),
)
async def enroll(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> EnrollmentResponse:
    """PUT, not POST: repeating the request leaves exactly one enrolment."""
    return await learning.enroll(db, user, course_id)


@router.delete(
    "/{course_id}/enrollment",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave a course",
    responses=error_responses(401, 403),
)
async def unenroll(course_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await learning.unenroll(db, user, course_id)
