"""Recommendations for learners, similar courses, and the administrators' lab."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import AdminUser, CurrentUser, DbSession, OptionalUser
from app.api.responses import error_responses
from app.schemas.recommendation import (
    AlgorithmDetail,
    LabCatalogue,
    ModelStatusOut,
    PreviewRequest,
    PreviewResult,
    RecommendationClick,
    RecommendationList,
    RecommenderConfig,
    RecommenderConfigOut,
    SimilarCourses,
)
from app.services import recommendations

router = APIRouter(tags=["recommendations"])


@router.get(
    "/recommendations",
    summary="Courses recommended to the current learner",
    responses=error_responses(401),
)
async def for_me(
    user: CurrentUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=20)] = 6
) -> RecommendationList:
    return await recommendations.for_learner(db, user, limit=limit)


@router.post(
    "/recommendations/clicks",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Record that a recommended course was opened",
    responses=error_responses(401, 404, 422),
)
async def click(body: RecommendationClick, user: CurrentUser, db: DbSession) -> None:
    await recommendations.record_click(db, user, body)


@router.get(
    "/courses/{course_id}/similar",
    summary="Published courses closest to this one",
    responses=error_responses(404),
)
async def similar(
    course_id: uuid.UUID,
    viewer: OptionalUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=12)] = 4,
) -> SimilarCourses:
    return await recommendations.similar_courses(db, viewer, course_id, limit=limit)


# --- Lab (administrators) ------------------------------------------------------------

lab = APIRouter(
    prefix="/recommenders", tags=["recommender lab"], responses=error_responses(401, 403)
)


@lab.get("", summary="Families, algorithms, model status and platform setting")
async def catalogue(_admin: AdminUser, db: DbSession) -> LabCatalogue:
    return await recommendations.lab_catalogue(db)


@lab.get("/settings", summary="Algorithm used for learners")
async def get_settings(_admin: AdminUser, db: DbSession) -> RecommenderConfigOut:
    return await recommendations.get_config(db)


@lab.put(
    "/settings",
    summary="Choose the algorithm used for learners",
    responses=error_responses(404, 422),
)
async def put_settings(
    body: RecommenderConfig, admin: AdminUser, db: DbSession
) -> RecommenderConfigOut:
    return await recommendations.set_config(db, admin, body)


@lab.get("/model", summary="State of the semantic model")
async def model(_admin: AdminUser) -> ModelStatusOut | None:
    return recommendations.model_status()


@lab.post(
    "/model/prepare",
    summary="Download and load the semantic model (in the background)",
    responses=error_responses(422),
)
async def prepare(_admin: AdminUser) -> ModelStatusOut | None:
    return recommendations.prepare_model()


@lab.get(
    "/{algorithm}", summary="One algorithm, with its source code", responses=error_responses(404)
)
async def detail(algorithm: str, _admin: AdminUser) -> AlgorithmDetail:
    return recommendations.algorithm_detail(algorithm)


@lab.post(
    "/{algorithm}/preview",
    summary="Run an algorithm on a composed profile",
    responses=error_responses(404, 422),
)
async def preview(
    algorithm: str, body: PreviewRequest, _admin: AdminUser, db: DbSession
) -> PreviewResult:
    return await recommendations.preview(db, algorithm, body)
