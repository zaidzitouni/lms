"""Lesson content and completion, for enrolled learners (and authors previewing)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession, SettingsDep, StorageDep
from app.api.responses import error_responses
from app.schemas.activity import FeedbackState, FeedbackUpdate, WatchReport, WatchState
from app.schemas.course import CourseProgress, LessonDetail, LessonProgressUpdate
from app.schemas.media import MediaLink
from app.schemas.quiz import QuizResult, QuizSubmission
from app.services import activity, learning, media, quizzes

router = APIRouter(prefix="/lessons", tags=["learning"], responses=error_responses(401, 404))


@router.get("/{lesson_id}", summary="Read a lesson", responses=error_responses(403))
async def get_lesson(
    lesson_id: uuid.UUID, user: CurrentUser, db: DbSession, settings: SettingsDep
) -> LessonDetail:
    detail = await learning.lesson_detail(db, settings, user, lesson_id)
    return await quizzes.attach_quiz(db, user, detail)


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


@router.post(
    "/{lesson_id}/watch",
    summary="Report the parts of a video that were played",
    responses=error_responses(403, 422),
)
async def report_watch(
    lesson_id: uuid.UUID,
    report: WatchReport,
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
) -> WatchState:
    """Sent by the player every 15 seconds of playback and on pause, seek,
    end and page exit. The lesson completes itself once enough is watched."""
    return await activity.report_watch(db, settings, user, lesson_id, report)


@router.put(
    "/{lesson_id}/feedback",
    summary="Was this lesson useful? (true, false, or null to withdraw)",
    responses=error_responses(403, 422),
)
async def set_feedback(
    lesson_id: uuid.UUID, data: FeedbackUpdate, user: CurrentUser, db: DbSession
) -> FeedbackState:
    return await activity.set_feedback(db, user, lesson_id, useful=data.useful)


@router.post(
    "/{lesson_id}/quiz/attempts",
    summary="Submit answers to a quiz",
    responses=error_responses(403, 422),
)
async def submit_quiz(
    lesson_id: uuid.UUID, submission: QuizSubmission, user: CurrentUser, db: DbSession
) -> QuizResult:
    """Enrolled learners: graded and recorded; passing completes the lesson.
    Authors previewing their course: graded only, nothing is stored."""
    return await quizzes.submit(db, user, lesson_id, submission)
