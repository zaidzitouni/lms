"""Learning analytics: indicators computed from the event log and progress.

Instructors see their own courses, administrators everything; both see
**aggregates only**. Individual activity leaves the platform only through
the export, where learners are replaced by pseudonyms.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import tempfile
import uuid
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import IO, Any

from sqlalchemy import Date, Select, cast, delete, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.config import Settings
from app.core.errors import InvalidInputError, PermissionDeniedError
from app.core.time import utcnow
from app.models.activity import (
    CourseFavorite,
    EventType,
    LearningEvent,
    LessonFeedback,
    VideoWatch,
)
from app.models.course import Course, CourseStatus, Enrollment, LessonKind, LessonProgress
from app.models.user import User, UserRole
from app.schemas.analytics import (
    CourseAnalytics,
    DailyActivity,
    Heatmap,
    LessonStats,
    Overview,
    SearchStat,
)
from app.services import catalog, intervals, studio


def _rate(part: int, whole: int) -> int:
    return part * 100 // whole if whole else 0


async def course_analytics(db: AsyncSession, user: User, course_id: uuid.UUID) -> CourseAnalytics:
    course = await studio.editable_course(db, user, course_id)  # owner or admin
    lessons = catalog.lessons_in_order(course)
    lesson_ids = [lesson.id for lesson in lessons]
    now = utcnow()

    enrolled = (
        await db.scalar(
            select(func.count()).select_from(Enrollment).where(Enrollment.course_id == course.id)
        )
        or 0
    )
    completed = (
        await db.scalar(
            select(func.count())
            .select_from(Enrollment)
            .where(Enrollment.course_id == course.id, Enrollment.completed_at.is_not(None))
        )
        or 0
    )

    async def active_since(days: int) -> int:
        return (
            await db.scalar(
                select(func.count(distinct(LearningEvent.user_id))).where(
                    LearningEvent.course_id == course.id,
                    LearningEvent.user_id.is_not(None),
                    LearningEvent.occurred_at >= now - timedelta(days=days),
                )
            )
            or 0
        )

    # Completed lessons per enrolled learner -> average progress.
    done_per_learner = (
        select(func.count().label("done"))
        .select_from(LessonProgress)
        .join(Enrollment, Enrollment.user_id == LessonProgress.user_id)
        .where(
            Enrollment.course_id == course.id,
            LessonProgress.lesson_id.in_(lesson_ids),
            LessonProgress.completed_at.is_not(None),
        )
        .group_by(LessonProgress.user_id)
        .subquery()
    )
    total_done = await db.scalar(select(func.coalesce(func.sum(done_per_learner.c.done), 0))) or 0
    average_progress = total_done * 100 // (enrolled * len(lessons)) if enrolled and lessons else 0

    viewers = dict(
        (
            await db.execute(
                select(LearningEvent.lesson_id, func.count(distinct(LearningEvent.user_id)))
                .where(
                    LearningEvent.type == EventType.LESSON_VIEWED,
                    LearningEvent.lesson_id.in_(lesson_ids),
                )
                .group_by(LearningEvent.lesson_id)
            )
        ).all()
    )
    completions = dict(
        (
            await db.execute(
                select(LessonProgress.lesson_id, func.count())
                .where(
                    LessonProgress.lesson_id.in_(lesson_ids),
                    LessonProgress.completed_at.is_not(None),
                )
                .group_by(LessonProgress.lesson_id)
            )
        ).all()
    )
    watched: dict[uuid.UUID, float] = dict(
        (
            await db.execute(
                select(VideoWatch.lesson_id, func.avg(VideoWatch.watched_seconds))
                .where(VideoWatch.lesson_id.in_(lesson_ids))
                .group_by(VideoWatch.lesson_id)
            )
        ).all()
    )
    feedback: dict[tuple[uuid.UUID, bool], int] = {
        (lesson_id, useful): count
        for lesson_id, useful, count in (
            await db.execute(
                select(LessonFeedback.lesson_id, LessonFeedback.useful, func.count())
                .where(LessonFeedback.lesson_id.in_(lesson_ids))
                .group_by(LessonFeedback.lesson_id, LessonFeedback.useful)
            )
        ).all()
    }

    stats = []
    for order, lesson in enumerate(lessons, start=1):
        average_seconds = watched.get(lesson.id)
        average_percent = (
            intervals.coverage_percent(int(average_seconds), lesson.duration_seconds)
            if lesson.kind is LessonKind.VIDEO and average_seconds is not None
            else None
        )
        done = completions.get(lesson.id, 0)
        stats.append(
            LessonStats(
                id=lesson.id,
                title=lesson.title,
                kind=lesson.kind,
                order=order,
                viewers=viewers.get(lesson.id, 0),
                completions=done,
                completion_rate=_rate(done, enrolled),
                average_watched_percent=average_percent,
                useful=feedback.get((lesson.id, True), 0),
                not_useful=feedback.get((lesson.id, False), 0),
            )
        )

    favorites = (
        await db.scalar(
            select(func.count())
            .select_from(CourseFavorite)
            .where(CourseFavorite.course_id == course.id)
        )
        or 0
    )
    return CourseAnalytics(
        course_id=course.id,
        title=course.title,
        enrolled=enrolled,
        completed=completed,
        completion_rate=_rate(completed, enrolled),
        average_progress=average_progress,
        active_learners_7_days=await active_since(7),
        active_learners_30_days=await active_since(30),
        favorites=favorites,
        lessons=stats,
    )


async def video_heatmap(
    db: AsyncSession, user: User, lesson_id: uuid.UUID, *, buckets: int
) -> Heatmap:
    course = await studio.editable_course(
        db, user, await catalog.course_id_of_lesson(db, lesson_id)
    )
    _module, lesson = catalog.find_lesson(course, lesson_id)
    if lesson.kind is not LessonKind.VIDEO or not lesson.duration_seconds:
        raise InvalidInputError(messages.HEATMAP_NEEDS_VIDEO, code="not_a_video")
    duration = lesson.duration_seconds
    buckets = min(buckets, duration)  # never smaller than one second
    rows = list(
        await db.scalars(select(VideoWatch.intervals).where(VideoWatch.lesson_id == lesson.id))
    )
    return Heatmap(
        lesson_id=lesson.id,
        duration_seconds=duration,
        bucket_seconds=round(duration / buckets, 3),
        learners=len(rows),
        counts=intervals.histogram(rows, duration=duration, buckets=buckets),
    )


async def overview(db: AsyncSession, *, days: int = 30) -> Overview:
    now = utcnow()
    since = now - timedelta(days=days)

    async def count(statement: Select[Any]) -> int:
        return int(await db.scalar(statement) or 0)

    day = cast(func.timezone("UTC", LearningEvent.occurred_at), Date)
    daily = (
        await db.execute(
            select(day, func.count(distinct(LearningEvent.user_id)), func.count())
            .where(LearningEvent.occurred_at >= since)
            .group_by(day)
            .order_by(day)
        )
    ).all()

    query = func.lower(LearningEvent.data["q"].astext)
    no_result = func.count().filter(LearningEvent.data["results"].astext == "0")
    searches = (
        await db.execute(
            select(query, func.count(), no_result)
            .where(
                LearningEvent.type == EventType.CATALOGUE_SEARCHED,
                LearningEvent.occurred_at >= since,
            )
            .group_by(query)
            .order_by(func.count().desc(), query)
            .limit(20)
        )
    ).all()

    return Overview(
        users=await count(select(func.count()).select_from(User)),
        published_courses=await count(
            select(func.count()).select_from(Course).where(Course.status == CourseStatus.PUBLISHED)
        ),
        enrollments=await count(select(func.count()).select_from(Enrollment)),
        completed_enrollments=await count(
            select(func.count()).select_from(Enrollment).where(Enrollment.completed_at.is_not(None))
        ),
        active_users_7_days=await count(
            select(func.count(distinct(LearningEvent.user_id))).where(
                LearningEvent.occurred_at >= now - timedelta(days=7)
            )
        ),
        daily_activity=[
            DailyActivity(day=when, active_users=users, events=events)
            for when, users, events in daily
        ],
        top_searches=[
            SearchStat(query=text, count=total, without_results=empty)
            for text, total, empty in searches
        ],
    )


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

EXPORT_COLUMNS = ("occurred_at", "event", "learner", "course_id", "lesson_id", "data")


def pseudonym(user_id: uuid.UUID | None, settings: Settings) -> str:
    """A stable, non-reversible identifier for exports.

    The same learner always gets the same pseudonym (so sequences can be
    analysed), but without the key it cannot be traced back to an account,
    and hashing the user id alone would not do: ids are guessable inputs.
    """
    if user_id is None:
        return ""
    key = settings.analytics_pseudonym_key.get_secret_value().encode()
    return "a_" + hmac.new(key, user_id.bytes, hashlib.sha256).hexdigest()[:16]


async def export_events(
    db: AsyncSession,
    settings: Settings,
    user: User,
    *,
    course_id: uuid.UUID | None,
    since: datetime | None,
    until: datetime | None,
) -> IO[bytes]:
    """Write the events to a temporary CSV file and return it, rewound.

    Rows are read in batches and written to a file that stays in memory up to
    a few megabytes, then moves to disk: a large export never fills memory.
    """
    if course_id is not None:
        await studio.editable_course(db, user, course_id)  # owner or admin
    elif user.role is not UserRole.ADMIN:
        raise PermissionDeniedError(messages.EXPORT_NEEDS_COURSE, code="course_required")

    conditions = []
    if course_id is not None:
        conditions.append(LearningEvent.course_id == course_id)
    if since is not None:
        conditions.append(LearningEvent.occurred_at >= since)
    if until is not None:
        conditions.append(LearningEvent.occurred_at < until)

    output = tempfile.SpooledTemporaryFile(max_size=5 * 1024 * 1024, mode="w+b")  # noqa: SIM115
    text = _TextAdapter(output)
    writer = csv.writer(text)
    writer.writerow(EXPORT_COLUMNS)
    result = await db.stream(
        select(LearningEvent)
        .where(*conditions)
        .order_by(LearningEvent.occurred_at, LearningEvent.id)
        .execution_options(yield_per=1000)
    )
    async for event in result.scalars():
        writer.writerow(
            (
                event.occurred_at.isoformat(),
                event.type.value,
                pseudonym(event.user_id, settings),
                event.course_id or "",
                event.lesson_id or "",
                json.dumps(event.data, ensure_ascii=False, sort_keys=True),
            )
        )
    output.seek(0)
    return output


class _TextAdapter:
    """Let ``csv.writer`` (text) write UTF-8 into a binary file."""

    def __init__(self, raw: IO[bytes]) -> None:
        self._raw = raw

    def write(self, text: str) -> int:
        return self._raw.write(text.encode("utf-8"))


def iter_file(file: IO[bytes], chunk_size: int = 64 * 1024) -> Iterator[bytes]:
    try:
        while chunk := file.read(chunk_size):
            yield chunk
    finally:
        file.close()


# ---------------------------------------------------------------------------
# Retention
# ---------------------------------------------------------------------------


async def purge_events(db: AsyncSession, settings: Settings, *, now: datetime | None = None) -> int:
    """Delete raw events older than the retention period; return how many.

    Derived state (progress, watched intervals, favourites, feedback) is
    kept: it is what the learner sees, not a record of their behaviour.
    """
    cutoff = (now or utcnow()) - timedelta(days=settings.event_retention_days)
    result = await db.execute(delete(LearningEvent).where(LearningEvent.occurred_at < cutoff))
    await db.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]
