"""Recording what learners do, and the state derived from it.

Events are recorded **where the action happens**, in the services, in the
same transaction as the change they describe: an enrolment and its
``course_enrolled`` event are committed together or not at all. The browser
only reports what nobody else can observe: which seconds of a video were
actually played (:func:`report_watch`).
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.config import Settings
from app.core.errors import InvalidInputError, PermissionDeniedError
from app.core.time import utcnow
from app.models.activity import CourseFavorite, EventType, LessonFeedback, VideoWatch
from app.models.course import Course, CourseStatus, LessonKind, LessonProgress
from app.models.user import User
from app.schemas.activity import FeedbackState, WatchReport, WatchState
from app.schemas.course import CourseSummary
from app.services import catalog, intervals, learning
from app.services.events import record

logger = logging.getLogger(__name__)

#: Playback may run at up to 2x; allow some slack for timers in background tabs.
PLAUSIBLE_SPEED = 2.5
#: Allowance for the first report of a lesson (no previous report to measure from).
FIRST_REPORT_ALLOWANCE_SECONDS = 300


# ---------------------------------------------------------------------------
# Video watching
# ---------------------------------------------------------------------------


async def report_watch(
    db: AsyncSession, settings: Settings, user: User, lesson_id: uuid.UUID, report: WatchReport
) -> WatchState:
    """Merge newly played segments, remember the position, maybe complete."""
    _module, lesson, course = await learning.lesson_with_course(db, lesson_id)
    enrollment = await learning.check_lesson_access(db, user, course)
    if lesson.kind is not LessonKind.VIDEO:
        raise InvalidInputError(messages.WATCH_NOT_A_VIDEO, code="not_a_video")
    if enrollment is None:  # an author previewing: nothing is recorded
        raise PermissionDeniedError(messages.PROGRESS_REQUIRES_ENROLLMENT, code="not_enrolled")

    duration = lesson.duration_seconds
    now = utcnow()
    watch = await db.get(VideoWatch, (user.id, lesson.id), with_for_update=True)
    new_segments = intervals.normalize(report.segments, duration=duration)

    # Plausibility, not proof: a report cannot claim more playback than the
    # time elapsed since the previous one allows. Browsers can be scripted,
    # so watch data is a signal, never a certificate.
    claimed = sum(end - start for start, end in new_segments)
    allowance = (
        FIRST_REPORT_ALLOWANCE_SECONDS
        if watch is None
        else PLAUSIBLE_SPEED * (now - watch.updated_at).total_seconds() + 30
    )
    if claimed > allowance:
        logger.warning("Implausible watch report for lesson %s: %ss claimed", lesson.id, claimed)
        raise InvalidInputError(messages.WATCH_IMPLAUSIBLE, code="watch_implausible")

    if watch is None:
        watch = VideoWatch(user_id=user.id, lesson_id=lesson.id, intervals=[], watched_seconds=0)
        db.add(watch)
    before = watch.watched_seconds
    merged = intervals.merge([*watch.intervals, *new_segments])
    watch.intervals = [[start, end] for start, end in merged]
    watch.watched_seconds = intervals.total(merged)
    position = int(report.position)
    watch.last_position_seconds = min(position, duration) if duration else position
    watch.updated_at = now

    if new_segments or report.ended:
        record(
            db,
            EventType.VIDEO_WATCHED,
            user=user,
            course_id=course.id,
            lesson_id=lesson.id,
            data={
                "session": str(report.session_id),
                "segments": [list(segment) for segment in new_segments],
                "new_seconds": watch.watched_seconds - before,
                "position": watch.last_position_seconds,
                "ended": report.ended,
            },
        )

    percent = intervals.coverage_percent(watch.watched_seconds, duration)
    progress_row = await db.get(LessonProgress, (user.id, lesson.id))
    completed = progress_row is not None and progress_row.completed_at is not None
    course_progress = None
    threshold = settings.video_completion_ratio * 100
    if not completed and percent is not None and percent >= threshold:
        await db.flush()
        course_progress = await learning.set_lesson_completion(
            db, user, lesson.id, completed=True, automatic=True
        )
        completed = True
    else:
        await db.commit()

    return WatchState(
        watched_seconds=watch.watched_seconds,
        duration_seconds=duration,
        watched_percent=percent,
        last_position_seconds=watch.last_position_seconds,
        completed=completed,
        course_progress=course_progress,
    )


# ---------------------------------------------------------------------------
# Favourites and feedback
# ---------------------------------------------------------------------------


async def set_favorite(
    db: AsyncSession, user: User, course_id: uuid.UUID, *, favorite: bool
) -> bool:
    """Bookmark a course the user can see (idempotent both ways)."""
    detail = await catalog.course_detail(db, user, course_id=course_id)  # 404 if hidden
    # RETURNING tells exactly whether a row was written or removed, so a
    # repeated request records no event.
    if favorite:
        changed = await db.scalar(
            insert(CourseFavorite)
            .values(user_id=user.id, course_id=detail.id)
            .on_conflict_do_nothing()
            .returning(CourseFavorite.course_id)
        )
    else:
        changed = await db.scalar(
            delete(CourseFavorite)
            .where(CourseFavorite.user_id == user.id, CourseFavorite.course_id == detail.id)
            .returning(CourseFavorite.course_id)
        )
    if changed is not None:
        record(
            db,
            EventType.COURSE_FAVORITED if favorite else EventType.COURSE_UNFAVORITED,
            user=user,
            course_id=detail.id,
        )
    await db.commit()
    return favorite


async def favorite_courses(db: AsyncSession, user: User) -> list[CourseSummary]:
    """The user's bookmarked courses that are still published, newest first."""
    rows = await db.scalars(
        select(CourseFavorite.course_id)
        .join(Course, Course.id == CourseFavorite.course_id)
        .where(CourseFavorite.user_id == user.id, Course.status == CourseStatus.PUBLISHED)
        .order_by(CourseFavorite.created_at.desc())
    )
    result = []
    for course_id in rows:
        detail = await catalog.course_detail(db, user, course_id=course_id)
        result.append(CourseSummary.model_validate(detail.model_dump()))
    return result


async def set_feedback(
    db: AsyncSession, user: User, lesson_id: uuid.UUID, *, useful: bool | None
) -> FeedbackState:
    _module, lesson, course = await learning.lesson_with_course(db, lesson_id)
    enrollment = await learning.check_lesson_access(db, user, course)
    if enrollment is None:
        raise PermissionDeniedError(messages.PROGRESS_REQUIRES_ENROLLMENT, code="not_enrolled")
    if useful is None:
        await db.execute(
            delete(LessonFeedback).where(
                LessonFeedback.user_id == user.id, LessonFeedback.lesson_id == lesson.id
            )
        )
    else:
        await db.execute(
            insert(LessonFeedback)
            .values(user_id=user.id, lesson_id=lesson.id, useful=useful)
            .on_conflict_do_update(
                index_elements=["user_id", "lesson_id"],
                set_={"useful": useful, "updated_at": utcnow()},
            )
        )
    record(
        db,
        EventType.LESSON_FEEDBACK,
        user=user,
        course_id=course.id,
        lesson_id=lesson.id,
        data={"useful": useful},
    )
    await db.commit()
    return FeedbackState(useful=useful)
