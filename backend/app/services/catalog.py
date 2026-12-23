"""Read side of the learning domain: catalogue, search, outlines, progress.

Visibility rules (one place, used by every reader):

=============  =====================================================
Status         Who can see the course
=============  =====================================================
``draft``      its owner and administrators
``published``  everyone, including anonymous visitors
``archived``   its owner, administrators and already-enrolled learners
=============  =====================================================

A course the viewer may not see answers **404**, never 403, so that the
existence of unpublished courses is not revealed.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, Subquery, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import messages
from app.core.errors import NotFoundError
from app.models.activity import CourseFavorite
from app.models.course import (
    Course,
    CourseModule,
    CourseStatus,
    Enrollment,
    Lesson,
    LessonProgress,
)
from app.models.user import LearnerLevel, User, UserRole
from app.schemas.course import (
    CourseDetail,
    CourseProgress,
    CourseSummary,
    LessonOutline,
    ModuleOutline,
)
from app.schemas.user import UserPublic
from app.services.text import like_pattern

CatalogueSort = Literal["relevance", "recent", "title"]


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------


def can_edit(course: Course, viewer: User | None) -> bool:
    return viewer is not None and (viewer.role is UserRole.ADMIN or viewer.id == course.owner_id)


def can_view(course: Course, viewer: User | None, *, enrolled: bool) -> bool:
    if course.status is CourseStatus.PUBLISHED or can_edit(course, viewer):
        return True
    return course.status is CourseStatus.ARCHIVED and enrolled


async def is_enrolled(db: AsyncSession, user: User | None, course_id: uuid.UUID) -> bool:
    if user is None:
        return False
    found = await db.scalar(
        select(exists().where(Enrollment.user_id == user.id, Enrollment.course_id == course_id))
    )
    return bool(found)


# ---------------------------------------------------------------------------
# Durations and progress
# ---------------------------------------------------------------------------


def total_minutes(video_seconds: int, estimated_minutes: int) -> int:
    """Videos count by their exact length (rounded up), the rest by estimate."""
    return math.ceil(video_seconds / 60) + estimated_minutes


async def completed_lesson_ids(
    db: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID
) -> set[uuid.UUID]:
    rows = await db.scalars(
        select(LessonProgress.lesson_id)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .where(
            LessonProgress.user_id == user_id,
            CourseModule.course_id == course_id,
            LessonProgress.completed_at.is_not(None),
        )
    )
    return set(rows)


def progress_of(
    lesson_ids: Sequence[uuid.UUID], completed: set[uuid.UUID], enrollment: Enrollment | None
) -> CourseProgress:
    done = sum(1 for lesson_id in lesson_ids if lesson_id in completed)
    total = len(lesson_ids)
    return CourseProgress(
        completed_lessons=done,
        total_lessons=total,
        # Floor, so that 99.6 % never displays as "100 %" before the end.
        percent=(done * 100) // total if total else 0,
        completed_at=enrollment.completed_at if enrollment else None,
    )


# ---------------------------------------------------------------------------
# Catalogue listing and search
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CatalogueFilters:
    q: str | None = None
    topic: str | None = None
    level: LearnerLevel | None = None
    tag: str | None = None
    sort: CatalogueSort | None = None


def _stats_subqueries() -> tuple[Subquery, Subquery]:
    """Per-course module counts and lesson statistics, joined into the listing."""
    modules = select(
        CourseModule.course_id.label("course_id"), func.count().label("module_count")
    ).group_by(CourseModule.course_id)
    lessons = (
        select(
            CourseModule.course_id.label("course_id"),
            func.count(Lesson.id).label("lesson_count"),
            func.coalesce(func.sum(Lesson.duration_seconds), 0).label("video_seconds"),
            func.coalesce(func.sum(Lesson.estimated_minutes), 0).label("estimated_minutes"),
        )
        .join(Lesson, Lesson.module_id == CourseModule.id)
        .group_by(CourseModule.course_id)
    )
    return modules.subquery(), lessons.subquery()


def _search_condition(q: str) -> tuple[ColumnElement[bool], ColumnElement[float]]:
    """French full-text match, plus a substring fallback on the title.

    * ``websearch_to_tsquery`` understands what users type: several words,
      ``"exact phrase"`` and ``-exclusion``; the French configuration stems
      words, so "recommandations" finds "recommandation";
    * the ILIKE fallback catches partial words ("pyth") that full-text
      search, which works on whole words, would miss.
    """
    query = func.websearch_to_tsquery("french", func.lms_unaccent(q))
    condition = or_(
        Course.search_vector.op("@@")(query),
        func.lms_unaccent(Course.title).ilike(func.lms_unaccent(like_pattern(q)), escape="\\"),
    )
    return condition, func.ts_rank(Course.search_vector, query)


async def list_published(
    db: AsyncSession,
    *,
    viewer: User | None,
    filters: CatalogueFilters,
    offset: int,
    limit: int,
) -> tuple[list[CourseSummary], int]:
    conditions: list[ColumnElement[bool]] = [Course.status == CourseStatus.PUBLISHED]
    rank: ColumnElement[float] | None = None
    if filters.q and filters.q.strip():
        condition, rank = _search_condition(filters.q.strip())
        conditions.append(condition)
    if filters.topic:
        conditions.append(func.lower(Course.topic) == filters.topic.strip().lower())
    if filters.level is not None:
        conditions.append(Course.level == filters.level)
    if filters.tag:
        conditions.append(Course.tags.contains([filters.tag.strip().lower()]))

    total = await db.scalar(select(func.count()).select_from(Course).where(*conditions)) or 0

    statement = _summary_statement(viewer).where(*conditions)
    sort = filters.sort or ("relevance" if rank is not None else "recent")
    if sort == "relevance" and rank is not None:
        statement = statement.order_by(rank.desc(), Course.published_at.desc(), Course.id)
    elif sort == "title":
        statement = statement.order_by(func.lms_unaccent(func.lower(Course.title)), Course.id)
    else:
        statement = statement.order_by(Course.published_at.desc().nulls_last(), Course.id)

    rows = (await db.execute(statement.offset(offset).limit(limit))).all()
    items = [_summary(row, viewer) for row in rows]
    return items, total


def _summary_statement(viewer: User | None) -> Select[Any]:
    """Courses with the counts a card shows, and the viewer's flags."""
    modules, lessons = _stats_subqueries()
    viewer_columns = (
        [
            exists().where(Enrollment.course_id == Course.id, Enrollment.user_id == viewer.id),
            exists().where(
                CourseFavorite.course_id == Course.id, CourseFavorite.user_id == viewer.id
            ),
        ]
        if viewer is not None
        else []
    )
    columns: list[Any] = [
        Course,
        func.coalesce(modules.c.module_count, 0),
        func.coalesce(lessons.c.lesson_count, 0),
        func.coalesce(lessons.c.video_seconds, 0),
        func.coalesce(lessons.c.estimated_minutes, 0),
    ]
    return (
        select(*columns, *viewer_columns)
        .outerjoin(modules, modules.c.course_id == Course.id)
        .outerjoin(lessons, lessons.c.course_id == Course.id)
        .options(selectinload(Course.owner))
    )


def _summary(row: Sequence[Any], viewer: User | None) -> CourseSummary:
    return CourseSummary(
        **course_fields(row[0]),
        module_count=row[1],
        lesson_count=row[2],
        total_minutes=total_minutes(row[3], row[4]),
        enrolled=bool(row[5]) if viewer is not None else None,
        favorite=bool(row[6]) if viewer is not None else None,
    )


async def published_summaries(
    db: AsyncSession, viewer: User | None, course_ids: list[uuid.UUID]
) -> list[CourseSummary]:
    """Cards of these published courses, in the order given (others skipped)."""
    if not course_ids:
        return []
    statement = _summary_statement(viewer).where(
        Course.id.in_(course_ids), Course.status == CourseStatus.PUBLISHED
    )
    found = {row[0].id: _summary(row, viewer) for row in (await db.execute(statement)).all()}
    return [found[course_id] for course_id in course_ids if course_id in found]


async def list_topics(db: AsyncSession) -> list[str]:
    """Distinct topics of published courses, for the catalogue filter."""
    rows = await db.scalars(
        select(Course.topic)
        .where(Course.status == CourseStatus.PUBLISHED)
        .distinct()
        .order_by(Course.topic)
    )
    return list(rows)


def course_fields(course: Course) -> dict[str, object]:
    return {
        "id": course.id,
        "slug": course.slug,
        "title": course.title,
        "summary": course.summary,
        "topic": course.topic,
        "level": course.level,
        "tags": course.tags,
        "status": course.status,
        "owner": UserPublic.model_validate(course.owner),
        "published_at": course.published_at,
    }


# ---------------------------------------------------------------------------
# Course tree and detail page
# ---------------------------------------------------------------------------


async def load_course_tree(
    db: AsyncSession, *, course_id: uuid.UUID | None = None, slug: str | None = None
) -> Course:
    """Load a course with its owner, modules and lessons, or raise 404.

    ``populate_existing`` refreshes objects already in the session, so a tree
    reloaded after an insert, deletion or reordering reflects the database
    rather than the lists loaded earlier in the same request.
    """
    statement = (
        select(Course)
        .options(
            selectinload(Course.owner),
            selectinload(Course.modules)
            .selectinload(CourseModule.lessons)
            .selectinload(Lesson.media),
        )
        .execution_options(populate_existing=True)
    )
    if course_id is not None:
        statement = statement.where(Course.id == course_id)
    else:
        statement = statement.where(Course.slug == slug)
    course = await db.scalar(statement)
    if course is None:
        raise NotFoundError(messages.COURSE_NOT_FOUND)
    return course


async def course_id_of_lesson(db: AsyncSession, lesson_id: uuid.UUID) -> uuid.UUID:
    course_id = await db.scalar(
        select(CourseModule.course_id)
        .join(Lesson, Lesson.module_id == CourseModule.id)
        .where(Lesson.id == lesson_id)
    )
    if course_id is None:
        raise NotFoundError(messages.LESSON_NOT_FOUND)
    return course_id


def find_module(course: Course, module_id: uuid.UUID) -> CourseModule:
    """A module of a loaded tree (taken from the tree, never lazily loaded)."""
    for module in course.modules:
        if module.id == module_id:
            return module
    raise NotFoundError(messages.MODULE_NOT_FOUND)


def find_lesson(course: Course, lesson_id: uuid.UUID) -> tuple[CourseModule, Lesson]:
    """A lesson of a loaded tree, with the module that contains it."""
    for module in course.modules:
        for lesson in module.lessons:
            if lesson.id == lesson_id:
                return module, lesson
    raise NotFoundError(messages.LESSON_NOT_FOUND)


def lessons_in_order(course: Course) -> list[Lesson]:
    """Every lesson of a loaded tree, in reading order (module, then lesson)."""
    return [lesson for module in course.modules for lesson in module.lessons]


def summary_from_tree(
    course: Course, *, enrolled: bool | None, favorite: bool | None = None
) -> CourseSummary:
    """Build a :class:`CourseSummary` from a course loaded by :func:`load_course_tree`."""
    lessons = lessons_in_order(course)
    return CourseSummary(
        **course_fields(course),
        module_count=len(course.modules),
        lesson_count=len(lessons),
        total_minutes=total_minutes(
            sum(lesson.duration_seconds or 0 for lesson in lessons),
            sum(lesson.estimated_minutes or 0 for lesson in lessons),
        ),
        enrolled=enrolled,
        favorite=favorite,
    )


async def course_detail(
    db: AsyncSession,
    viewer: User | None,
    *,
    course_id: uuid.UUID | None = None,
    slug: str | None = None,
) -> CourseDetail:
    course = await load_course_tree(db, course_id=course_id, slug=slug)
    enrollment = (
        await db.scalar(
            select(Enrollment).where(
                Enrollment.user_id == viewer.id, Enrollment.course_id == course.id
            )
        )
        if viewer is not None
        else None
    )
    if not can_view(course, viewer, enrolled=enrollment is not None):
        raise NotFoundError(messages.COURSE_NOT_FOUND)

    lessons = lessons_in_order(course)
    completed = (
        await completed_lesson_ids(db, viewer.id, course.id)
        if viewer is not None and enrollment is not None
        else set()
    )

    def outline(lesson: Lesson) -> LessonOutline:
        result = LessonOutline.model_validate(lesson)
        if enrollment is not None:
            result.completed = lesson.id in completed
        return result

    favorite = (
        await db.get(CourseFavorite, (viewer.id, course.id)) is not None
        if viewer is not None
        else None
    )
    summary = summary_from_tree(
        course,
        enrolled=(enrollment is not None) if viewer is not None else None,
        favorite=favorite,
    )
    return CourseDetail(
        **summary.model_dump(),
        description=course.description,
        modules=[
            ModuleOutline(
                id=module.id,
                title=module.title,
                description=module.description,
                position=module.position,
                lessons=[outline(lesson) for lesson in module.lessons],
            )
            for module in course.modules
        ],
        can_edit=can_edit(course, viewer),
        progress=(
            progress_of([lesson.id for lesson in lessons], completed, enrollment)
            if enrollment is not None
            else None
        ),
    )
