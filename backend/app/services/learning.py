"""Learner actions: enrolment, reading lessons and recording completion."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import messages
from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.core.time import utcnow
from app.models.activity import CourseFavorite, EventType, LessonFeedback, VideoWatch
from app.models.course import (
    Course,
    CourseModule,
    CourseStatus,
    Enrollment,
    Lesson,
    LessonKind,
    LessonProgress,
)
from app.models.user import User
from app.schemas.course import (
    CourseProgress,
    CourseRef,
    EnrollmentResponse,
    LessonDetail,
    ModuleRef,
    MyCourse,
)
from app.schemas.media import MediaInfo
from app.services import catalog, events, intervals

# ---------------------------------------------------------------------------
# Enrolment
# ---------------------------------------------------------------------------


async def enroll(db: AsyncSession, user: User, course_id: uuid.UUID) -> EnrollmentResponse:
    """Enrol ``user`` in a published course. Idempotent: enrolling twice is harmless."""
    course = await catalog.load_course_tree(db, course_id=course_id)
    enrollment = await _enrollment(db, user.id, course.id)
    if enrollment is None:
        if course.status is CourseStatus.ARCHIVED:
            raise ConflictError(messages.COURSE_CLOSED, code="course_closed")
        if course.status is not CourseStatus.PUBLISHED:
            raise NotFoundError(messages.COURSE_NOT_FOUND)
        # ON CONFLICT DO NOTHING: two simultaneous clicks create one row.
        created = await db.scalar(
            insert(Enrollment)
            .values(id=uuid.uuid4(), user_id=user.id, course_id=course.id)
            .on_conflict_do_nothing(index_elements=["user_id", "course_id"])
            .returning(Enrollment.id)
        )
        if created is not None:
            events.record(db, EventType.COURSE_ENROLLED, user=user, course_id=course.id)
        await db.commit()
        enrollment = await _enrollment(db, user.id, course.id)
        if enrollment is None:  # pragma: no cover - the row was just written
            raise RuntimeError("enrolment vanished after insert")
    progress = await _progress(db, user, course, enrollment)
    return EnrollmentResponse(
        course_id=course.id, enrolled_at=enrollment.enrolled_at, progress=progress
    )


async def unenroll(db: AsyncSession, user: User, course_id: uuid.UUID) -> None:
    """Leave a course. Lesson progress is kept, should the learner come back."""
    removed = await db.scalar(
        delete(Enrollment)
        .where(Enrollment.user_id == user.id, Enrollment.course_id == course_id)
        .returning(Enrollment.id)
    )
    if removed is not None:
        events.record(db, EventType.COURSE_LEFT, user=user, course_id=course_id)
    await db.commit()


async def my_courses(db: AsyncSession, user: User) -> list[MyCourse]:
    """The learner's courses, most recently joined first, with progress."""
    rows = (
        await db.execute(
            select(Enrollment, Course)
            .join(Course, Course.id == Enrollment.course_id)
            .options(
                selectinload(Course.owner),
                selectinload(Course.modules).selectinload(CourseModule.lessons),
            )
            .where(Enrollment.user_id == user.id, Course.status != CourseStatus.DRAFT)
            .order_by(Enrollment.enrolled_at.desc())
        )
    ).all()
    result = []
    for enrollment, course in rows:
        completed = await catalog.completed_lesson_ids(db, user.id, course.id)
        lesson_ids = [lesson.id for lesson in catalog.lessons_in_order(course)]
        favorite = await db.get(CourseFavorite, (user.id, course.id)) is not None
        result.append(
            MyCourse(
                course=catalog.summary_from_tree(course, enrolled=True, favorite=favorite),
                enrolled_at=enrollment.enrolled_at,
                progress=catalog.progress_of(lesson_ids, completed, enrollment),
            )
        )
    return result


# ---------------------------------------------------------------------------
# Lessons
# ---------------------------------------------------------------------------


async def lesson_with_course(
    db: AsyncSession, lesson_id: uuid.UUID
) -> tuple[CourseModule, Lesson, Course]:
    # The whole tree is needed anyway, for previous/next navigation.
    course_id = await catalog.course_id_of_lesson(db, lesson_id)
    course = await catalog.load_course_tree(db, course_id=course_id)
    module, lesson = catalog.find_lesson(course, lesson_id)
    return module, lesson, course


async def check_lesson_access(db: AsyncSession, user: User, course: Course) -> Enrollment | None:
    """Authors and admins may preview; learners need an enrolment.

    Returns the enrolment (``None`` for an author previewing).
    """
    enrollment = await _enrollment(db, user.id, course.id)
    if catalog.can_edit(course, user):
        return enrollment
    if not catalog.can_view(course, user, enrolled=enrollment is not None):
        raise NotFoundError(messages.LESSON_NOT_FOUND)  # do not reveal drafts
    if enrollment is None:
        raise PermissionDeniedError(messages.NOT_ENROLLED, code="not_enrolled")
    return enrollment


async def lesson_detail(
    db: AsyncSession, settings: Settings, user: User, lesson_id: uuid.UUID
) -> LessonDetail:
    module, lesson, course = await lesson_with_course(db, lesson_id)
    enrollment = await check_lesson_access(db, user, course)

    ordered = catalog.lessons_in_order(course)
    index = next(i for i, item in enumerate(ordered) if item.id == lesson.id)
    completed: bool | None = None
    watched_percent = resume = feedback = None
    if enrollment is not None:
        progress = await db.get(LessonProgress, (user.id, lesson.id))
        completed = progress is not None and progress.completed_at is not None
        if lesson.kind is LessonKind.VIDEO:
            watch = await db.get(VideoWatch, (user.id, lesson.id))
            watched_percent, resume = video_resume(watch, lesson.duration_seconds)
        answer = await db.get(LessonFeedback, (user.id, lesson.id))
        feedback = answer.useful if answer else None
        # Only learners' views count; an author's preview is not activity.
        await events.record_lesson_view(db, settings, user, course, lesson)
        await db.commit()

    return LessonDetail(
        id=lesson.id,
        title=lesson.title,
        kind=lesson.kind,
        body=lesson.body,
        duration_seconds=lesson.duration_seconds,
        estimated_minutes=lesson.estimated_minutes,
        course=CourseRef(id=course.id, slug=course.slug, title=course.title),
        module=ModuleRef(id=module.id, title=module.title),
        previous_lesson_id=ordered[index - 1].id if index > 0 else None,
        next_lesson_id=ordered[index + 1].id if index + 1 < len(ordered) else None,
        completed=completed,
        media=MediaInfo.model_validate(lesson.media) if lesson.media else None,
        watched_percent=watched_percent,
        resume_position_seconds=resume,
        feedback=feedback,
    )


async def set_lesson_completion(
    db: AsyncSession,
    user: User,
    lesson_id: uuid.UUID,
    *,
    completed: bool,
    automatic: bool = False,
) -> CourseProgress:
    """Mark a lesson done (or not done) and return the course progress.

    The first time every lesson is complete, the enrolment records a
    ``completed_at`` milestone.
    """
    _module, lesson, course = await lesson_with_course(db, lesson_id)
    enrollment = await check_lesson_access(db, user, course)
    if enrollment is None:  # an author previewing their own course
        raise PermissionDeniedError(messages.PROGRESS_REQUIRES_ENROLLMENT, code="not_enrolled")

    previous = await db.get(LessonProgress, (user.id, lesson.id))
    was_completed = previous is not None and previous.completed_at is not None
    if was_completed != completed:
        events.record(
            db,
            EventType.LESSON_COMPLETED if completed else EventType.LESSON_UNCOMPLETED,
            user=user,
            course_id=course.id,
            lesson_id=lesson.id,
            data={"automatic": automatic},
        )

    now = utcnow()
    await db.execute(
        insert(LessonProgress)
        .values(user_id=user.id, lesson_id=lesson.id, completed_at=now if completed else None)
        .on_conflict_do_update(
            index_elements=["user_id", "lesson_id"],
            set_={"completed_at": now if completed else None, "updated_at": now},
        )
    )
    progress = await _progress(db, user, course, enrollment)
    # A milestone: the first time every lesson is done. Un-ticking a lesson
    # later does not erase the fact that the course was once completed.
    finished = progress.total_lessons and progress.completed_lessons == progress.total_lessons
    if finished and enrollment.completed_at is None:
        enrollment.completed_at = now
    await db.commit()
    return progress.model_copy(update={"completed_at": enrollment.completed_at})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

#: Below this position, or past 95 % of the video, resuming makes no sense.
RESUME_MIN_SECONDS = 5
RESUME_MAX_RATIO = 0.95


def video_resume(watch: VideoWatch | None, duration: int | None) -> tuple[int, int | None]:
    """(share watched, position to resume at) of a learner's video."""
    if watch is None:
        return 0, None
    percent = intervals.coverage_percent(watch.watched_seconds, duration) or 0
    position = watch.last_position_seconds
    near_end = duration is not None and position >= duration * RESUME_MAX_RATIO
    return percent, None if position < RESUME_MIN_SECONDS or near_end else position


async def _enrollment(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> Enrollment | None:
    return await db.scalar(
        select(Enrollment).where(Enrollment.user_id == user_id, Enrollment.course_id == course_id)
    )


async def _progress(
    db: AsyncSession, user: User, course: Course, enrollment: Enrollment
) -> CourseProgress:
    completed = await catalog.completed_lesson_ids(db, user.id, course.id)
    lesson_ids = [lesson.id for lesson in catalog.lessons_in_order(course)]
    return catalog.progress_of(lesson_ids, completed, enrollment)
