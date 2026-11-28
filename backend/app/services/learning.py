"""Learner actions: enrolment, reading lessons and recording completion."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import messages
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.core.time import utcnow
from app.models.course import Course, CourseModule, CourseStatus, Enrollment, Lesson, LessonProgress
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
from app.services import catalog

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
        await db.execute(
            insert(Enrollment)
            .values(id=uuid.uuid4(), user_id=user.id, course_id=course.id)
            .on_conflict_do_nothing(index_elements=["user_id", "course_id"])
        )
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
    await db.execute(
        delete(Enrollment).where(Enrollment.user_id == user.id, Enrollment.course_id == course_id)
    )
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
        result.append(
            MyCourse(
                course=catalog.summary_from_tree(course, enrolled=True),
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


async def lesson_detail(db: AsyncSession, user: User, lesson_id: uuid.UUID) -> LessonDetail:
    module, lesson, course = await lesson_with_course(db, lesson_id)
    enrollment = await check_lesson_access(db, user, course)

    ordered = catalog.lessons_in_order(course)
    index = next(i for i, item in enumerate(ordered) if item.id == lesson.id)
    completed: bool | None = None
    if enrollment is not None:
        progress = await db.get(LessonProgress, (user.id, lesson.id))
        completed = progress is not None and progress.completed_at is not None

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
    )


async def set_lesson_completion(
    db: AsyncSession, user: User, lesson_id: uuid.UUID, *, completed: bool
) -> CourseProgress:
    """Mark a lesson done (or not done) and return the course progress.

    The first time every lesson is complete, the enrolment records a
    ``completed_at`` milestone.
    """
    _module, lesson, course = await lesson_with_course(db, lesson_id)
    enrollment = await check_lesson_access(db, user, course)
    if enrollment is None:  # an author previewing their own course
        raise PermissionDeniedError(messages.PROGRESS_REQUIRES_ENROLLMENT, code="not_enrolled")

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
