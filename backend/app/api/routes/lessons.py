"""Lesson content and completion, for enrolled learners (and authors previewing)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.api.responses import error_responses
from app.schemas.course import CourseProgress, LessonDetail, LessonProgressUpdate
from app.services import learning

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
