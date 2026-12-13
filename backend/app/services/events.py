"""Writing to the event log (``learning_events``).

Kept apart from the services that call it, so that any service can record
an event without import cycles.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.time import utcnow
from app.models.activity import EventType, LearningEvent
from app.models.course import Course, Lesson
from app.models.user import User


def record(
    db: AsyncSession,
    event_type: EventType,
    *,
    user: User | None,
    course_id: uuid.UUID | None = None,
    lesson_id: uuid.UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """Add an event to the current transaction (the caller commits)."""
    db.add(
        LearningEvent(
            type=event_type,
            user_id=user.id if user else None,
            course_id=course_id,
            lesson_id=lesson_id,
            data=data or {},
        )
    )


async def record_lesson_view(
    db: AsyncSession, settings: Settings, user: User, course: Course, lesson: Lesson
) -> None:
    """One view per learner, lesson and time window.

    The page asks for the lesson again when the browser tab regains focus;
    without this window, switching tabs would count as new views.
    """
    since = utcnow() - timedelta(minutes=settings.lesson_view_window_minutes)
    recent = await db.scalar(
        select(
            exists().where(
                LearningEvent.type == EventType.LESSON_VIEWED,
                LearningEvent.user_id == user.id,
                LearningEvent.lesson_id == lesson.id,
                LearningEvent.occurred_at >= since,
            )
        )
    )
    if not recent:
        record(
            db,
            EventType.LESSON_VIEWED,
            user=user,
            course_id=course.id,
            lesson_id=lesson.id,
            data={"kind": lesson.kind.value},
        )
