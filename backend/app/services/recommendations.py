"""Recommendations: from the database to the recommender package and back.

This module is the only one that knows both worlds. It

* loads the catalogue as ``Item`` objects (published courses, their text,
  enrolment counts and ages, "utile ?" answers);
* builds a learner's ``Profile`` (declared interests, enrolled, finished and
  favourite courses, what to exclude);
* runs the configured algorithm in a worker thread (NumPy work must not
  block the event loop);
* turns the result into course cards and logs what was shown, so step 11
  can measure clicks against impressions.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.errors import InvalidInputError, NotFoundError
from app.core.time import utcnow
from app.models.activity import CourseFavorite, EventType, LessonFeedback
from app.models.course import Course, CourseModule, CourseStatus, Enrollment, Lesson
from app.models.recommendation import RecommenderSettings
from app.models.user import User
from app.recommenders import semantic
from app.recommenders.base import Context, HistoryEntry, Item, ModelUnavailable, Profile
from app.recommenders.parameters import InvalidParameters, validate
from app.recommenders.registry import DEFAULT_ALGORITHM, FAMILIES, REGISTRY, Spec
from app.recommenders.service import Result, UnknownAlgorithm, recommend
from app.recommenders.text import course_document
from app.schemas.recommendation import (
    AlgorithmDetail,
    AlgorithmOut,
    FamilyOut,
    LabCatalogue,
    ModelStatusOut,
    ParameterOut,
    PreviewEntry,
    PreviewRequest,
    PreviewResult,
    RecommendationClick,
    RecommendationList,
    RecommendedCourse,
    RecommenderConfig,
    RecommenderConfigOut,
    SimilarCourses,
    SourceFile,
    Surface,
)
from app.services import catalog, events

#: How much each relation to a past course says about the learner.
WEIGHTS = {"enrolled": 1.0, "completed": 2.0, "favorite": 0.5}
RELATIONS = {"enrolled": "suivez", "completed": "avez terminé", "favorite": "avez mis en favori"}
TRENDING_HORIZON = timedelta(days=365)
SIMILAR_ALGORITHM = "tfidf"

# --- Loading -----------------------------------------------------------------------------


async def load_items(db: AsyncSession, now: datetime) -> tuple[Item, ...]:
    """The published catalogue, sorted by id."""
    courses = list(await db.scalars(select(Course).where(Course.status == CourseStatus.PUBLISHED)))
    if not courses:
        return ()
    ids = [course.id for course in courses]

    outline: dict[uuid.UUID, list[str]] = defaultdict(list)
    titles_rows = await db.execute(
        select(CourseModule.course_id, CourseModule.title, Lesson.title)
        .outerjoin(Lesson, Lesson.module_id == CourseModule.id)
        .where(CourseModule.course_id.in_(ids))
        .order_by(CourseModule.course_id, CourseModule.position, Lesson.position)
    )
    for course_id, module_title, lesson_title in titles_rows.all():
        titles = outline[course_id]
        if module_title not in titles:
            titles.append(module_title)
        if lesson_title:
            titles.append(lesson_title)

    learners: dict[uuid.UUID, int] = {
        course_id: count
        for course_id, count in (
            await db.execute(
                select(Enrollment.course_id, func.count(func.distinct(Enrollment.user_id)))
                .where(Enrollment.course_id.in_(ids))
                .group_by(Enrollment.course_id)
            )
        ).all()
    }

    ages: dict[uuid.UUID, list[float]] = defaultdict(list)
    enrolment_rows = await db.execute(
        select(Enrollment.course_id, Enrollment.enrolled_at).where(
            Enrollment.course_id.in_(ids), Enrollment.enrolled_at >= now - TRENDING_HORIZON
        )
    )
    for course_id, enrolled_at in enrolment_rows.all():
        ages[course_id].append(max((now - enrolled_at).total_seconds() / 86_400, 0.0))

    feedback: dict[uuid.UUID, tuple[int, int]] = {}
    feedback_rows = await db.execute(
        select(
            CourseModule.course_id,
            func.count(case((LessonFeedback.useful.is_(True), 1))),
            func.count(case((LessonFeedback.useful.is_(False), 1))),
        )
        .join(Lesson, Lesson.id == LessonFeedback.lesson_id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .where(CourseModule.course_id.in_(ids))
        .group_by(CourseModule.course_id)
    )
    for course_id, useful, not_useful in feedback_rows.all():
        feedback[course_id] = (useful, not_useful)

    items = [
        Item(
            id=str(course.id),
            title=course.title,
            document=course_document(
                title=course.title,
                topic=course.topic,
                tags=course.tags,
                summary=course.summary,
                description=course.description,
                outline=outline[course.id],
            ),
            topic=course.topic,
            tags=tuple(course.tags),
            level=course.level.value,
            published_at=course.published_at,
            learners=learners.get(course.id, 0),
            enrolment_ages_days=tuple(sorted(ages[course.id])),
            useful=feedback.get(course.id, (0, 0))[0],
            not_useful=feedback.get(course.id, (0, 0))[1],
        )
        for course in courses
    ]
    return tuple(sorted(items, key=lambda item: item.id))


def _history(relations: dict[str, set[str]]) -> tuple[HistoryEntry, ...]:
    """One entry per course; the strongest relation names it."""
    entries = []
    for course_id in sorted(relations):
        kinds = relations[course_id]
        weight = sum(WEIGHTS[kind] for kind in kinds if kind != "completed")
        if "completed" in kinds:
            weight = WEIGHTS["completed"] + (WEIGHTS["favorite"] if "favorite" in kinds else 0)
        strongest = next(k for k in ("completed", "enrolled", "favorite") if k in kinds)
        entries.append(HistoryEntry(course_id, weight, RELATIONS[strongest]))
    return tuple(entries)


def _seed(user_id: uuid.UUID) -> int:
    return user_id.int % 2**32


async def load_profile(db: AsyncSession, user: User) -> Profile:
    relations: dict[str, set[str]] = defaultdict(set)
    enrolled: set[str] = set()
    for course_id, completed_at in (
        await db.execute(
            select(Enrollment.course_id, Enrollment.completed_at).where(
                Enrollment.user_id == user.id
            )
        )
    ).all():
        key = str(course_id)
        enrolled.add(key)
        relations[key].add("completed" if completed_at else "enrolled")
    for course_id in await db.scalars(
        select(CourseFavorite.course_id).where(CourseFavorite.user_id == user.id)
    ):
        relations[str(course_id)].add("favorite")
    owned = {str(i) for i in await db.scalars(select(Course.id).where(Course.owner_id == user.id))}
    return Profile(
        interests=tuple(user.interests),
        history=_history(relations),
        exclude=frozenset(enrolled | owned),
        level=user.level.value if user.level else None,
        seed=_seed(user.id),
    )


# --- Platform configuration --------------------------------------------------------------


async def get_config(db: AsyncSession) -> RecommenderConfigOut:
    row = await db.get(RecommenderSettings, 1)
    if row is None or row.algorithm not in REGISTRY:
        # Nothing configured yet, or an algorithm removed from the code.
        return RecommenderConfigOut(algorithm=DEFAULT_ALGORITHM, parameters={}, updated_at=None)
    return RecommenderConfigOut(
        algorithm=row.algorithm, parameters=row.parameters, updated_at=row.updated_at
    )


async def set_config(
    db: AsyncSession, admin: User, config: RecommenderConfig
) -> RecommenderConfigOut:
    spec = _spec(config.algorithm)
    parameters = _checked(spec, config.parameters)
    if spec.semantic and not _available(spec):
        raise InvalidInputError(messages.RECOMMENDER_MODEL_NOT_READY, code="model_not_ready")
    row = await db.get(RecommenderSettings, 1)
    if row is None:
        row = RecommenderSettings(id=1, algorithm=spec.id, parameters={}, updated_by=admin.id)
        db.add(row)
    row.algorithm = spec.id
    # Store only what differs from the defaults: new defaults then apply.
    row.parameters = {
        name: value for name, value in parameters.items() if value != spec.parameters[name].default
    }
    row.updated_by = admin.id
    await db.commit()
    await db.refresh(row)
    return RecommenderConfigOut(
        algorithm=row.algorithm, parameters=row.parameters, updated_at=row.updated_at
    )


def _spec(algorithm: str) -> Spec:
    try:
        return REGISTRY[algorithm]
    except KeyError:
        raise NotFoundError(messages.RECOMMENDER_NOT_FOUND, code="unknown_algorithm") from None


def _checked(spec: Spec, parameters: dict[str, Any]) -> dict[str, Any]:
    try:
        return validate(spec.parameters, parameters)
    except InvalidParameters as error:
        raise InvalidInputError(str(error), code="invalid_parameters") from None


def _available(spec: Spec) -> bool:
    if not spec.semantic:
        return True
    status = semantic.status()
    return status is not None and status.state == "ready"


# --- Running ----------------------------------------------------------------------------


async def _run(
    context: Context,
    algorithm: str,
    *,
    limit: int,
    parameters: dict[str, Any],
    fill: bool,
) -> Result:
    try:
        return await asyncio.to_thread(
            recommend, algorithm, context, limit=limit, parameters=parameters, fill=fill
        )
    except InvalidParameters as error:
        raise InvalidInputError(str(error), code="invalid_parameters") from None
    except UnknownAlgorithm:
        raise NotFoundError(messages.RECOMMENDER_NOT_FOUND, code="unknown_algorithm") from None


async def for_learner(
    db: AsyncSession, user: User, *, limit: int, surface: Surface = "dashboard"
) -> RecommendationList:
    now = utcnow()
    config = await get_config(db)
    context = Context(await load_items(db, now), await load_profile(db, user), now)
    result = await _run(
        context, config.algorithm, limit=limit, parameters=config.parameters, fill=True
    )
    ids = [uuid.UUID(context.items[entry.index].id) for entry in result.entries]
    cards = {card.id: card for card in await catalog.published_summaries(db, user, ids)}
    items = [
        RecommendedCourse(
            course=cards[course_id],
            score=round(entry.score, 4),
            reason=entry.reason,
            filled=entry.index in result.filled,
        )
        for course_id, entry in zip(ids, result.entries, strict=True)
        if course_id in cards
    ]
    if items:
        events.record(
            db,
            EventType.RECOMMENDATIONS_SHOWN,
            user=user,
            data={
                "surface": surface,
                "algorithm": result.algorithm,
                "effective_algorithm": result.effective_algorithm,
                "version": result.version,
                "course_ids": [str(item.course.id) for item in items],
                "filled": [item.filled for item in items],
            },
        )
        await db.commit()
    return RecommendationList(
        algorithm=result.algorithm,
        effective_algorithm=result.effective_algorithm,
        fallback=result.fallback,
        items=items,
    )


async def similar_courses(
    db: AsyncSession, viewer: User | None, course_id: uuid.UUID, *, limit: int
) -> SimilarCourses:
    """Courses whose text is closest to this one (TF-IDF), without filling."""
    now = utcnow()
    items = await load_items(db, now)
    key = str(course_id)
    if key not in {item.id for item in items}:
        raise NotFoundError(messages.COURSE_NOT_FOUND)
    # The course plays the part of a one-course history: "courses close to
    # what you are looking at".
    profile = Profile(history=(HistoryEntry(key, 1.0),), exclude=frozenset({key}))
    result = await _run(
        Context(items, profile, now),
        SIMILAR_ALGORITHM,
        limit=limit,
        parameters={"profile_source": "history"},
        fill=False,
    )
    if result.fallback:  # nothing similar enough: show nothing rather than noise
        return SimilarCourses(algorithm=SIMILAR_ALGORITHM, items=[])
    ids = [uuid.UUID(items[entry.index].id) for entry in result.entries]
    return SimilarCourses(
        algorithm=SIMILAR_ALGORITHM, items=await catalog.published_summaries(db, viewer, ids)
    )


async def record_click(db: AsyncSession, user: User, click: RecommendationClick) -> None:
    exists = await db.scalar(
        select(Course.id).where(
            Course.id == click.course_id, Course.status == CourseStatus.PUBLISHED
        )
    )
    if exists is None:
        raise NotFoundError(messages.COURSE_NOT_FOUND)
    events.record(
        db,
        EventType.RECOMMENDATION_CLICKED,
        user=user,
        course_id=click.course_id,
        data={"surface": click.surface, "algorithm": click.algorithm, "position": click.position},
    )
    await db.commit()


# --- Lab -----------------------------------------------------------------------------------


def _describe(spec: Spec) -> AlgorithmOut:
    return AlgorithmOut(
        id=spec.id,
        name=spec.name,
        family=spec.family,
        summary=spec.summary,
        steps=list(spec.steps),
        formula=spec.formula,
        limitations=list(spec.limitations),
        parameters={
            name: ParameterOut.model_validate(parameter.describe())
            for name, parameter in spec.parameters.items()
        },
        semantic=spec.semantic,
        personalised=spec.personalised,
        original=spec.original,
        version=spec.version,
        available=_available(spec),
    )


def model_status() -> ModelStatusOut | None:
    status = semantic.status()
    if status is None:
        return None
    return ModelStatusOut(
        state=status.state, model=status.model, revision=status.revision, error=status.error
    )


async def lab_catalogue(db: AsyncSession) -> LabCatalogue:
    return LabCatalogue(
        families=[FamilyOut(id=f.id, name=f.name, description=f.description) for f in FAMILIES],
        algorithms=[_describe(spec) for spec in REGISTRY.values()],
        model=model_status(),
        settings=await get_config(db),
    )


def algorithm_detail(algorithm: str) -> AlgorithmDetail:
    spec = _spec(algorithm)
    return AlgorithmDetail(
        **_describe(spec).model_dump(),
        sources=[SourceFile(path=path, content=text) for path, text in spec.read_sources()],
    )


def prepare_model() -> ModelStatusOut | None:
    try:
        semantic.encoder().prepare()
    except ModelUnavailable as error:
        raise InvalidInputError(str(error), code="model_unavailable") from None
    return model_status()


def _preview_profile(request: PreviewRequest, known: Iterable[str]) -> Profile:
    available = set(known)
    relations: dict[str, set[str]] = defaultdict(set)
    for entry in request.history:
        key = str(entry.course_id)
        if key not in available:
            raise InvalidInputError(messages.RECOMMENDER_HISTORY_UNKNOWN, code="unknown_course")
        relations[key].add(entry.relation)
    # As for a real learner: enrolled and finished courses are not
    # recommended again; a favourite alone can be.
    excluded = {key for key, kinds in relations.items() if kinds & {"enrolled", "completed"}}
    return Profile(
        interests=tuple(request.interests),
        history=_history(relations),
        exclude=frozenset(excluded),
    )


async def preview(db: AsyncSession, algorithm: str, request: PreviewRequest) -> PreviewResult:
    spec = _spec(algorithm)
    now = utcnow()
    items = await load_items(db, now)
    context = Context(items, _preview_profile(request, (item.id for item in items)), now)
    result = await _run(
        context, spec.id, limit=request.limit, parameters=request.parameters, fill=request.fill
    )
    entries = []
    shown = [uuid.UUID(context.items[entry.index].id) for entry in result.entries]
    slugs: dict[uuid.UUID, str] = {
        course_id: slug
        for course_id, slug in (
            await db.execute(select(Course.id, Course.slug).where(Course.id.in_(shown)))
        ).all()
    }
    for entry in result.entries:
        item = context.items[entry.index]
        course_id = uuid.UUID(item.id)
        entries.append(
            PreviewEntry(
                course_id=course_id,
                slug=slugs.get(course_id, ""),
                title=item.title,
                topic=item.topic,
                score=round(entry.score, 6),
                reason=entry.reason,
                details={k: round(v, 6) for k, v in entry.details.items()},
                filled=entry.index in result.filled,
            )
        )
    return PreviewResult(
        algorithm=result.algorithm,
        effective_algorithm=result.effective_algorithm,
        fallback=result.fallback,
        parameters=result.parameters,
        elapsed_ms=result.elapsed_ms,
        metadata=result.metadata,
        catalogue_size=len(items),
        candidate_count=len(context.candidates),
        entries=entries,
    )
