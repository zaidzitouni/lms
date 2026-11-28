"""Lesson content and completion, for enrolled learners (and authors previewing)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession, SettingsDep, StorageDep
from app.api.responses import error_responses
from app.schemas.course import CourseProgress, LessonDetail, LessonProgressUpdate
from app.schemas.media import MediaLink
from app.services import learning, media

router = APIRouter(prefix="/lessons", tags=["learning"], responses=error_responses(401, 404))


@router.get("/{lesson_id}", summary="Read a lesson", responses=error_responses(403))
async def get_lesson(lesson_id: uuid.UUID, user: CurrentUser, db: DbSession) -> LessonDetail:
    return await learning.lesson_detail(db, user, lesson_id)


@router.put(
    "/{lesson_id}/progress",
    summary="Mark a lesson as completed or not",
    responses=error_responses(403, 422),
)
async def set_progress(
    lesson_id: uuid.UUID, data: LessonProgressUpdate, user: CurrentUser, db: DbSession
) -> CourseProgress:
    return await learning.set_lesson_completion(db, user, lesson_id, completed=data.completed)


@router.get(
    "/{lesson_id}/media",
    summary="Temporary address of the lesson's video or PDF",
    responses=error_responses(403, 503),
)
async def get_media_link(
    lesson_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    storage: StorageDep,
    settings: SettingsDep,
) -> MediaLink:
    """The browser plays or opens ``url`` directly from object storage.

    The address is signed for this one file and expires at ``expires_at``;
    ask again for a new one. It is never stored or shared.
    """
    return await media.media_link(db, storage, settings, user, lesson_id)
