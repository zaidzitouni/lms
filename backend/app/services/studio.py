"""Write side of the learning domain: course authoring ("studio").

Rules enforced here:

* **Ownership**: instructors edit their own courses; administrators edit all.
* **Status workflow**::

      draft --publish--> published <--archive/republish--> archived
        ^                    |
        +--- unpublish ------+   (only while nobody is enrolled)

  Publishing requires at least one lesson, and no text lesson may be empty.
* **History protection**: once a course has been published (``published_at``
  set), its modules and lessons may be edited and reordered but no longer
  deleted, nor may the course itself. Learners' progress, and from step 7
  their interaction events, refer to these rows; archiving is the way to
  retire a course.
* **Search document**: every change to titles, summary, topic or tags
  rebuilds the text that PostgreSQL indexes for full-text search.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import messages
from app.core.errors import ConflictError, InvalidInputError, NotFoundError, PermissionDeniedError
from app.core.storage import Storage, delete_quietly
from app.core.time import utcnow
from app.models.course import (
    Course,
    CourseModule,
    CourseStatus,
    Enrollment,
    Lesson,
    LessonKind,
)
from app.models.media import MediaAsset
from app.models.quiz import QuizQuestion
from app.models.user import User, UserRole
from app.schemas.course import (
    CourseCreate,
    CourseUpdate,
    LessonCreate,
    LessonUpdate,
    ModuleCreate,
    ModuleUpdate,
    StudioCourse,
    StudioCourseListItem,
)
from app.schemas.user import UserPublic
from app.services import catalog
from app.services.text import slugify

# Allowed status transitions (from -> set of destinations).
TRANSITIONS: dict[CourseStatus, frozenset[CourseStatus]] = {
    CourseStatus.DRAFT: frozenset({CourseStatus.PUBLISHED}),
    CourseStatus.PUBLISHED: frozenset({CourseStatus.ARCHIVED, CourseStatus.DRAFT}),
    CourseStatus.ARCHIVED: frozenset({CourseStatus.PUBLISHED}),
}


# ---------------------------------------------------------------------------
# Loading and permissions
# ---------------------------------------------------------------------------


def _ensure_editor(course: Course, user: User) -> None:
    if not catalog.can_edit(course, user):
        raise PermissionDeniedError(messages.NOT_COURSE_OWNER, code="not_course_owner")


async def editable_course(db: AsyncSession, user: User, course_id: uuid.UUID) -> Course:
    course = await catalog.load_course_tree(db, course_id=course_id)
    _ensure_editor(course, user)
    return course


async def _editable_module(
    db: AsyncSession, user: User, module_id: uuid.UUID
) -> tuple[CourseModule, Course]:
    course_id = await db.scalar(select(CourseModule.course_id).where(CourseModule.id == module_id))
    if course_id is None:
        raise NotFoundError(messages.MODULE_NOT_FOUND)
    course = await editable_course(db, user, course_id)
    return catalog.find_module(course, module_id), course


async def editable_lesson(
    db: AsyncSession, user: User, lesson_id: uuid.UUID
) -> tuple[CourseModule, Lesson, Course]:
    course = await editable_course(db, user, await catalog.course_id_of_lesson(db, lesson_id))
    module, lesson = catalog.find_lesson(course, lesson_id)
    return module, lesson, course


def _ensure_structure_deletable(course: Course) -> None:
    if course.published_at is not None:
        raise ConflictError(messages.STRUCTURE_LOCKED, code="structure_locked")


async def _enrollment_count(db: AsyncSession, course_id: uuid.UUID) -> int:
    count = await db.scalar(
        select(func.count()).select_from(Enrollment).where(Enrollment.course_id == course_id)
    )
    return count or 0


# ---------------------------------------------------------------------------
# Search document and slugs
# ---------------------------------------------------------------------------


def _build_search_document(course: Course) -> str:
    parts = [course.title, course.summary, course.topic, " ".join(course.tags)]
    for module in course.modules:
        parts.append(module.title)
        parts.extend(lesson.title for lesson in module.lessons)
    return "\n".join(part for part in parts if part)


async def _refresh_search(db: AsyncSession, course_id: uuid.UUID) -> None:
    """Rebuild the indexed text from a freshly loaded tree, then commit."""
    await db.flush()
    course = await catalog.load_course_tree(db, course_id=course_id)
    course.search_document = _build_search_document(course)
    await db.commit()


async def _slug_taken(db: AsyncSession, slug: str, *, exclude: uuid.UUID | None = None) -> bool:
    condition = Course.slug == slug
    if exclude is not None:
        condition = condition & (Course.id != exclude)
    return bool(await db.scalar(select(exists().where(condition))))


async def _unique_slug(db: AsyncSession, title: str) -> str:
    """``base``, then ``base-2``, ``base-3``, ... until unused."""
    base = slugify(title, max_length=72)
    candidate, suffix = base, 2
    while await _slug_taken(db, candidate):
        candidate, suffix = f"{base}-{suffix}", suffix + 1
    return candidate


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


async def list_courses(
    db: AsyncSession,
    user: User,
    *,
    status: CourseStatus | None,
    offset: int,
    limit: int,
) -> tuple[list[StudioCourseListItem], int]:
    """An instructor's own courses; every course for an administrator."""
    conditions = []
    if user.role is not UserRole.ADMIN:
        conditions.append(Course.owner_id == user.id)
    if status is not None:
        conditions.append(Course.status == status)

    total = await db.scalar(select(func.count()).select_from(Course).where(*conditions)) or 0
    lesson_count = (
        select(func.count(Lesson.id))
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .where(CourseModule.course_id == Course.id)
        .scalar_subquery()
    )
    enrollment_count = (
        select(func.count(Enrollment.id)).where(Enrollment.course_id == Course.id).scalar_subquery()
    )
    rows = (
        await db.execute(
            select(Course, lesson_count, enrollment_count)
            .options(selectinload(Course.owner))
            .where(*conditions)
            .order_by(Course.updated_at.desc(), Course.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    items = [
        StudioCourseListItem(
            id=course.id,
            slug=course.slug,
            title=course.title,
            status=course.status,
            owner=UserPublic.model_validate(course.owner),
            lesson_count=lessons,
            enrollment_count=enrolled,
            updated_at=course.updated_at,
        )
        for course, lessons, enrolled in rows
    ]
    return items, total


async def get_course(db: AsyncSession, user: User, course_id: uuid.UUID) -> StudioCourse:
    course = await editable_course(db, user, course_id)
    return StudioCourse.model_validate(course).model_copy(
        update={
            "enrollment_count": await _enrollment_count(db, course.id),
            "structure_deletable": course.published_at is None,
        }
    )


async def create_course(db: AsyncSession, owner: User, data: CourseCreate) -> StudioCourse:
    course = Course(
        **data.model_dump(),
        slug=await _unique_slug(db, data.title),
        owner_id=owner.id,
        status=CourseStatus.DRAFT,
    )
    db.add(course)
    await db.flush()
    await _refresh_search(db, course.id)
    return await get_course(db, owner, course.id)


async def update_course(
    db: AsyncSession, user: User, course_id: uuid.UUID, changes: CourseUpdate
) -> StudioCourse:
    course = await editable_course(db, user, course_id)
    data = changes.model_dump(exclude_unset=True)
    if "slug" in data and await _slug_taken(db, data["slug"], exclude=course.id):
        raise ConflictError(messages.SLUG_TAKEN, code="slug_taken")
    for field, value in data.items():
        setattr(course, field, value)
    await _refresh_search(db, course.id)
    return await get_course(db, user, course.id)


def _ensure_publishable(course: Course, quiz_questions: dict[uuid.UUID, int]) -> None:
    lessons = catalog.lessons_in_order(course)
    if not lessons:
        raise ConflictError(messages.COURSE_EMPTY, code="course_empty")
    for lesson in lessons:
        if lesson.kind is LessonKind.TEXT and not lesson.body.strip():
            raise ConflictError(
                messages.TEXT_LESSON_EMPTY.format(title=lesson.title), code="lesson_empty"
            )
        if lesson.kind in (LessonKind.VIDEO, LessonKind.DOCUMENT) and lesson.media is None:
            raise ConflictError(
                messages.LESSON_MEDIA_MISSING.format(title=lesson.title),
                code="lesson_media_missing",
            )
        if lesson.kind is LessonKind.QUIZ and not quiz_questions.get(lesson.id):
            raise ConflictError(messages.QUIZ_EMPTY.format(title=lesson.title), code="quiz_empty")


async def change_status(
    db: AsyncSession, user: User, course_id: uuid.UUID, new_status: CourseStatus
) -> StudioCourse:
    course = await editable_course(db, user, course_id)
    if new_status is course.status:
        return await get_course(db, user, course.id)  # idempotent
    if new_status not in TRANSITIONS[course.status]:
        raise ConflictError(messages.INVALID_STATUS_TRANSITION, code="invalid_transition")

    if new_status is CourseStatus.PUBLISHED:
        quiz_ids = [
            lesson.id
            for lesson in catalog.lessons_in_order(course)
            if lesson.kind is LessonKind.QUIZ
        ]
        _ensure_publishable(course, await _question_counts(db, quiz_ids))
        course.published_at = course.published_at or utcnow()
    elif new_status is CourseStatus.DRAFT and await _enrollment_count(db, course.id):
        raise ConflictError(messages.UNPUBLISH_WITH_LEARNERS, code="has_learners")

    course.status = new_status
    await db.commit()
    return await get_course(db, user, course.id)


async def transfer_ownership(
    db: AsyncSession, admin: User, course_id: uuid.UUID, owner_id: uuid.UUID
) -> StudioCourse:
    """Give a course to another instructor (administrators only, checked by the route).

    Needed before an instructor's account can be deleted: a course always
    has an owner.
    """
    course = await editable_course(db, admin, course_id)
    owner = await db.get(User, owner_id)
    if (
        owner is None
        or not owner.is_active
        or owner.role not in (UserRole.INSTRUCTOR, UserRole.ADMIN)
    ):
        raise InvalidInputError(messages.OWNER_NOT_INSTRUCTOR, code="invalid_owner")
    course.owner_id = owner.id
    await db.commit()
    return await get_course(db, admin, course.id)


async def _question_counts(db: AsyncSession, lesson_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Number of questions per quiz lesson (for the publication check)."""
    if not lesson_ids:
        return {}
    rows = await db.execute(
        select(QuizQuestion.lesson_id, func.count())
        .where(QuizQuestion.lesson_id.in_(lesson_ids))
        .group_by(QuizQuestion.lesson_id)
    )
    return {lesson_id: count for lesson_id, count in rows.all()}


async def delete_course(
    db: AsyncSession, storage: Storage, user: User, course_id: uuid.UUID
) -> None:
    course = await editable_course(db, user, course_id)
    if course.published_at is not None:
        raise ConflictError(messages.COURSE_DELETE_LOCKED, code="structure_locked")
    keys = await _object_keys(
        db, [lesson.id for module in course.modules for lesson in module.lessons]
    )
    await db.delete(course)  # modules, lessons and media rows follow (cascade)
    await db.commit()
    await delete_quietly(storage, keys)


# ---------------------------------------------------------------------------
# Modules
# ---------------------------------------------------------------------------


async def add_module(
    db: AsyncSession, user: User, course_id: uuid.UUID, data: ModuleCreate
) -> StudioCourse:
    course = await editable_course(db, user, course_id)
    db.add(CourseModule(**data.model_dump(), course_id=course.id, position=len(course.modules) + 1))
    await _refresh_search(db, course.id)
    return await get_course(db, user, course.id)


async def update_module(
    db: AsyncSession, user: User, module_id: uuid.UUID, changes: ModuleUpdate
) -> StudioCourse:
    module, course = await _editable_module(db, user, module_id)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(module, field, value)
    await _refresh_search(db, course.id)
    return await get_course(db, user, course.id)


async def delete_module(
    db: AsyncSession, storage: Storage, user: User, module_id: uuid.UUID
) -> StudioCourse:
    module, course = await _editable_module(db, user, module_id)
    _ensure_structure_deletable(course)
    keys = await _object_keys(db, [lesson.id for lesson in module.lessons])
    await db.delete(module)
    await db.flush()
    _renumber([m for m in course.modules if m.id != module.id])
    await _refresh_search(db, course.id)
    await delete_quietly(storage, keys)
    return await get_course(db, user, course.id)


async def reorder_modules(
    db: AsyncSession, user: User, course_id: uuid.UUID, ids: Sequence[uuid.UUID]
) -> StudioCourse:
    course = await editable_course(db, user, course_id)
    _renumber(_in_requested_order(course.modules, ids))
    await db.commit()
    return await get_course(db, user, course.id)


# ---------------------------------------------------------------------------
# Lessons
# ---------------------------------------------------------------------------


async def add_lesson(
    db: AsyncSession, user: User, module_id: uuid.UUID, data: LessonCreate
) -> StudioCourse:
    module, course = await _editable_module(db, user, module_id)
    db.add(Lesson(**data.model_dump(), module_id=module.id, position=len(module.lessons) + 1))
    await _refresh_search(db, course.id)
    return await get_course(db, user, course.id)


async def update_lesson(
    db: AsyncSession, user: User, lesson_id: uuid.UUID, changes: LessonUpdate
) -> StudioCourse:
    _module, lesson, course = await editable_lesson(db, user, lesson_id)
    data = changes.model_dump(exclude_unset=True)
    emptied = lesson.kind is LessonKind.TEXT and "body" in data and not data["body"].strip()
    if emptied and course.status is CourseStatus.PUBLISHED:
        # Emptying a lesson that learners are reading would break the course.
        raise InvalidInputError(
            messages.TEXT_LESSON_EMPTY.format(title=lesson.title), code="lesson_empty"
        )
    for field, value in data.items():
        setattr(lesson, field, value)
    await _refresh_search(db, course.id)
    return await get_course(db, user, course.id)


async def delete_lesson(
    db: AsyncSession, storage: Storage, user: User, lesson_id: uuid.UUID
) -> StudioCourse:
    module, lesson, course = await editable_lesson(db, user, lesson_id)
    _ensure_structure_deletable(course)
    keys = await _object_keys(db, [lesson.id])
    await db.delete(lesson)
    await db.flush()
    _renumber([item for item in module.lessons if item.id != lesson.id])
    await _refresh_search(db, course.id)
    await delete_quietly(storage, keys)
    return await get_course(db, user, course.id)


async def reorder_lessons(
    db: AsyncSession, user: User, module_id: uuid.UUID, ids: Sequence[uuid.UUID]
) -> StudioCourse:
    module, course = await _editable_module(db, user, module_id)
    _renumber(_in_requested_order(module.lessons, ids))
    await db.commit()
    return await get_course(db, user, course.id)


async def _object_keys(db: AsyncSession, lesson_ids: Sequence[uuid.UUID]) -> list[str]:
    """Storage keys of every asset (any status) of the given lessons.

    Read before a deletion: the cascade removes the rows, and the objects
    must then be removed from the bucket too.
    """
    if not lesson_ids:
        return []
    rows = await db.scalars(
        select(MediaAsset.object_key).where(MediaAsset.lesson_id.in_(lesson_ids))
    )
    return list(rows)


# ---------------------------------------------------------------------------
# Ordering helpers
# ---------------------------------------------------------------------------


def _in_requested_order[T: (CourseModule, Lesson)](
    items: Sequence[T], ids: Sequence[uuid.UUID]
) -> list[T]:
    """Return ``items`` sorted as ``ids``, which must list each item exactly once."""
    by_id = {item.id: item for item in items}
    if len(ids) != len(set(ids)) or set(ids) != set(by_id):
        raise InvalidInputError(messages.REORDER_MISMATCH, code="reorder_mismatch")
    return [by_id[item_id] for item_id in ids]


def _renumber(items: Sequence[CourseModule | Lesson]) -> None:
    """Positions are always 1..n without gaps."""
    for position, item in enumerate(items, start=1):
        item.position = position
