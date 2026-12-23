"""Course, module and lesson schemas.

Three families of views exist, one per audience:

* **catalogue** (:class:`CourseSummary`, :class:`CourseDetail`): what any
  visitor may see of a published course; outlines carry lesson *titles* only;
* **learning** (:class:`LessonDetail`, :class:`CourseProgress`): lesson
  content and progress, for enrolled learners;
* **studio** (``Studio*``): the complete editable tree, for the course's
  author and administrators.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.core import messages
from app.models.course import CourseStatus, LessonKind
from app.models.user import LearnerLevel
from app.schemas.media import MediaInfo

# Re-exported (explicit form, for mypy): defined apart to avoid an import cycle.
from app.schemas.progress import CourseProgress as CourseProgress
from app.schemas.quiz import QuizView
from app.schemas.user import UserPublic

# ---------------------------------------------------------------------------
# Field types
# ---------------------------------------------------------------------------


def _collapse_whitespace(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError(messages.FIELD_NOT_NULLABLE)
    return value


Title = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_collapse_whitespace)]
Topic = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_collapse_whitespace)]


def _normalize_tags(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = " ".join(raw.split()).lower()
        if not 1 <= len(value) <= 50:
            raise ValueError(messages.TAG_INVALID)
        if value not in seen:
            seen.add(value)
            cleaned.append(value)
    return cleaned


Tags = Annotated[list[str], Field(max_length=10), AfterValidator(_normalize_tags)]

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _valid_slug(value: str) -> str:
    if not SLUG_PATTERN.fullmatch(value):
        raise ValueError(messages.SLUG_INVALID)
    return value


Slug = Annotated[str, Field(min_length=3, max_length=80), AfterValidator(_valid_slug)]

EstimatedMinutes = Annotated[int, Field(ge=0, le=24 * 60)]


class _PartialUpdate(BaseModel):
    """Base of PATCH bodies: unknown fields rejected, ``null`` only where allowed."""

    model_config = ConfigDict(extra="forbid")


def _reject_null(value: object) -> object:
    if value is None:
        raise ValueError(messages.FIELD_NOT_NULLABLE)
    return value


# ---------------------------------------------------------------------------
# Studio requests
# ---------------------------------------------------------------------------


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    summary: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=20_000)
    topic: Topic
    level: LearnerLevel
    tags: Tags = Field(default_factory=list)


class CourseUpdate(_PartialUpdate):
    title: Title | None = None
    slug: Slug | None = None
    summary: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=20_000)
    topic: Topic | None = None
    level: LearnerLevel | None = None
    tags: Tags | None = None

    _not_null = field_validator("*")(_reject_null)


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CourseStatus


class ModuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: str = Field(default="", max_length=5_000)


class ModuleUpdate(_PartialUpdate):
    title: Title | None = None
    description: str | None = Field(default=None, max_length=5_000)

    _not_null = field_validator("*")(_reject_null)


class LessonCreate(BaseModel):
    """A new lesson. A video's duration is measured from its file (step 4),
    never typed in, so it is not part of this request."""

    model_config = ConfigDict(extra="forbid")

    title: Title
    kind: LessonKind
    body: str = Field(default="", max_length=100_000)
    estimated_minutes: EstimatedMinutes | None = None


class LessonUpdate(_PartialUpdate):
    """The lesson kind is fixed at creation: a video lesson stays a video."""

    title: Title | None = None
    body: str | None = Field(default=None, max_length=100_000)
    estimated_minutes: EstimatedMinutes | None = None

    @field_validator("title", "body")
    @classmethod
    def not_null(cls, value: object) -> object:
        return _reject_null(value)


class OwnerChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner_id: uuid.UUID


class Reorder(BaseModel):
    """The complete list of child ids, in the desired order."""

    model_config = ConfigDict(extra="forbid")

    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


# ---------------------------------------------------------------------------
# Catalogue responses
# ---------------------------------------------------------------------------


class CourseSummary(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    summary: str
    topic: str
    level: LearnerLevel
    tags: list[str]
    status: CourseStatus
    owner: UserPublic
    module_count: int
    lesson_count: int
    total_minutes: int
    published_at: datetime | None
    #: ``None`` for anonymous visitors, else whether the viewer is enrolled.
    enrolled: bool | None = None
    #: ``None`` for anonymous visitors, else whether the viewer bookmarked it.
    favorite: bool | None = None


class LessonOutline(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    kind: LessonKind
    position: int
    duration_seconds: int | None
    estimated_minutes: int | None
    #: ``None`` unless the viewer is enrolled.
    completed: bool | None = None


class ModuleOutline(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    position: int
    lessons: list[LessonOutline]


class CourseDetail(CourseSummary):
    description: str
    modules: list[ModuleOutline]
    can_edit: bool
    progress: CourseProgress | None = None


class MyCourse(BaseModel):
    course: CourseSummary
    enrolled_at: datetime
    progress: CourseProgress


class EnrollmentResponse(BaseModel):
    course_id: uuid.UUID
    enrolled_at: datetime
    progress: CourseProgress


# ---------------------------------------------------------------------------
# Learning responses
# ---------------------------------------------------------------------------


class CourseRef(BaseModel):
    id: uuid.UUID
    slug: str
    title: str


class ModuleRef(BaseModel):
    id: uuid.UUID
    title: str


class LessonDetail(BaseModel):
    id: uuid.UUID
    title: str
    kind: LessonKind
    body: str
    duration_seconds: int | None
    estimated_minutes: int | None
    course: CourseRef
    module: ModuleRef
    previous_lesson_id: uuid.UUID | None
    next_lesson_id: uuid.UUID | None
    #: ``None`` when the viewer is the author previewing without enrolment.
    completed: bool | None
    #: File facts; the address itself comes from ``GET /lessons/{id}/media``.
    media: MediaInfo | None = None
    #: Videos, enrolled learners: share watched and where to resume (seconds).
    watched_percent: int | None = None
    resume_position_seconds: int | None = None
    #: The learner's answer to "was this lesson useful?".
    feedback: bool | None = None
    #: Quiz lessons: questions (without answers) and the learner's results.
    quiz: QuizView | None = None


class LessonProgressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    completed: bool


# ---------------------------------------------------------------------------
# Studio responses
# ---------------------------------------------------------------------------


class StudioLesson(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    kind: LessonKind
    position: int
    body: str
    duration_seconds: int | None
    estimated_minutes: int | None
    updated_at: datetime
    #: The verified file (video and document lessons).
    media: MediaInfo | None = None
    #: Quizzes: score needed to pass.
    pass_percent: int | None = None


class StudioModule(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    position: int
    lessons: list[StudioLesson]


class StudioCourse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    summary: str
    description: str
    topic: str
    level: LearnerLevel
    tags: list[str]
    status: CourseStatus
    owner: UserPublic
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime
    modules: list[StudioModule]
    enrollment_count: int = 0
    #: False once the course has been published: deletions are then refused.
    structure_deletable: bool = True


class StudioCourseListItem(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    status: CourseStatus
    owner: UserPublic
    lesson_count: int
    enrollment_count: int
    updated_at: datetime
