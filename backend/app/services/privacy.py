"""A learner's rights over their data: obtain a copy, and erase the account.

These implement the rights of access and portability (a complete copy in a
machine-readable format) and the right to erasure of the GDPR.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.errors import ConflictError, InvalidInputError
from app.core.security import verify_password
from app.core.time import utcnow
from app.models.activity import CourseFavorite, LearningEvent, LessonFeedback, VideoWatch
from app.models.course import Course, CourseModule, Enrollment, Lesson, LessonProgress
from app.models.user import User
from app.schemas.user import UserPrivate


async def export_personal_data(db: AsyncSession, user: User) -> dict[str, Any]:
    """Everything stored about ``user``, as plain JSON-ready data."""
    lesson_names = {
        lesson_id: {"lesson": lesson_title, "course": course_title}
        for lesson_id, lesson_title, course_title in (
            await db.execute(
                select(Lesson.id, Lesson.title, Course.title)
                .join(CourseModule, CourseModule.id == Lesson.module_id)
                .join(Course, Course.id == CourseModule.course_id)
            )
        ).all()
    }
    course_names = dict((await db.execute(select(Course.id, Course.title))).all())

    def lesson_ref(lesson_id: Any) -> dict[str, str]:
        return lesson_names.get(lesson_id, {"lesson": "(supprimée)", "course": ""})

    enrollments = await db.scalars(select(Enrollment).where(Enrollment.user_id == user.id))
    progress = await db.scalars(select(LessonProgress).where(LessonProgress.user_id == user.id))
    watches = await db.scalars(select(VideoWatch).where(VideoWatch.user_id == user.id))
    favorites = await db.scalars(select(CourseFavorite).where(CourseFavorite.user_id == user.id))
    feedback = await db.scalars(select(LessonFeedback).where(LessonFeedback.user_id == user.id))
    events = await db.scalars(
        select(LearningEvent)
        .where(LearningEvent.user_id == user.id)
        .order_by(LearningEvent.occurred_at, LearningEvent.id)
    )

    return {
        "generated_at": utcnow().isoformat(),
        "account": UserPrivate.model_validate(user).model_dump(mode="json"),
        "enrollments": [
            {
                "course": course_names.get(item.course_id, ""),
                "enrolled_at": item.enrolled_at.isoformat(),
                "completed_at": item.completed_at.isoformat() if item.completed_at else None,
            }
            for item in enrollments
        ],
        "lessons_completed": [
            {**lesson_ref(item.lesson_id), "completed_at": item.completed_at.isoformat()}
            for item in progress
            if item.completed_at is not None
        ],
        "videos_watched": [
            {
                **lesson_ref(item.lesson_id),
                "watched_seconds": item.watched_seconds,
                "last_position_seconds": item.last_position_seconds,
                "intervals": item.intervals,
            }
            for item in watches
        ],
        "favorite_courses": [
            {"course": course_names.get(item.course_id, ""), "since": item.created_at.isoformat()}
            for item in favorites
        ],
        "lesson_feedback": [
            {**lesson_ref(item.lesson_id), "useful": item.useful} for item in feedback
        ],
        "activity": [
            {
                "occurred_at": event.occurred_at.isoformat(),
                "event": event.type.value,
                "course": course_names.get(event.course_id, "") if event.course_id else "",
                "lesson": lesson_ref(event.lesson_id)["lesson"] if event.lesson_id else "",
                "details": event.data,
            }
            for event in events
        ],
    }


async def delete_account(db: AsyncSession, user: User, *, password: str) -> None:
    """Erase the account and everything attached to it.

    Sessions, enrolments, progress, watched intervals, favourites and
    feedback are deleted with it (database cascades). Events are kept with
    their user set to NULL: they still count in totals (views, searches,
    reports), but nothing links them to a person any more, so the learner
    also disappears from figures that count *distinct* learners, the heat
    map and the completion rates. That is what erasure means.

    The password is asked again: a session left open on a shared computer
    must not be enough to destroy an account.
    """
    if not verify_password(password, user.password_hash).valid:
        raise InvalidInputError(messages.CURRENT_PASSWORD_INVALID, code="wrong_password")
    owns_courses = await db.scalar(select(exists().where(Course.owner_id == user.id)))
    if owns_courses:
        raise ConflictError(messages.DELETE_ACCOUNT_OWNS_COURSES, code="owns_courses")
    await db.delete(user)
    await db.commit()
