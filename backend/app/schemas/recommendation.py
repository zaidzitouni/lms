"""Recommendations for learners, and the administrators' lab."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.course import CourseSummary
from app.schemas.user import Interests

Surface = Literal["dashboard", "similar"]
Relation = Literal["enrolled", "completed", "favorite"]

# --- Learners ------------------------------------------------------------------------


class RecommendedCourse(BaseModel):
    course: CourseSummary
    #: Score of the algorithm; only comparable within one list.
    score: float
    #: Why, in French.
    reason: str
    #: Added by popularity to complete a short list.
    filled: bool = False


class RecommendationList(BaseModel):
    algorithm: str
    effective_algorithm: str
    #: Why the configured algorithm was replaced (French), if it was.
    fallback: str | None
    items: list[RecommendedCourse]


class SimilarCourses(BaseModel):
    algorithm: str
    items: list[CourseSummary]


class RecommendationClick(BaseModel):
    course_id: uuid.UUID
    algorithm: str = Field(max_length=50)
    position: int = Field(ge=0, le=49)
    surface: Surface


# --- Lab ------------------------------------------------------------------------------


class ParameterChoice(BaseModel):
    value: str
    label: str


class ParameterOut(BaseModel):
    label: str
    help: str
    kind: Literal["number", "integer", "choice"]
    default: float | int | str
    minimum: float | None
    maximum: float | None
    choices: list[ParameterChoice]


class FamilyOut(BaseModel):
    id: str
    name: str
    description: str


class AlgorithmOut(BaseModel):
    id: str
    name: str
    family: str
    summary: str
    steps: list[str]
    formula: str
    limitations: list[str]
    parameters: dict[str, ParameterOut]
    semantic: bool
    personalised: bool
    original: bool
    version: str
    #: False while the semantic model is not ready.
    available: bool


class SourceFile(BaseModel):
    path: str
    content: str


class AlgorithmDetail(AlgorithmOut):
    sources: list[SourceFile]


class ModelStatusOut(BaseModel):
    state: Literal["not_installed", "not_prepared", "loading", "ready", "error"]
    model: str
    revision: str
    error: str | None


class RecommenderConfig(BaseModel):
    algorithm: str = Field(max_length=50)
    parameters: dict[str, Any] = Field(default_factory=dict)


class RecommenderConfigOut(RecommenderConfig):
    updated_at: datetime | None


class LabCatalogue(BaseModel):
    families: list[FamilyOut]
    algorithms: list[AlgorithmOut]
    model: ModelStatusOut | None
    settings: RecommenderConfigOut


class PreviewHistory(BaseModel):
    course_id: uuid.UUID
    relation: Relation = "enrolled"


class PreviewRequest(BaseModel):
    """A made-up learner: interests and past courses chosen in the lab.

    The lab never loads a real learner's history: administrators study
    algorithms on profiles they compose, not on people.
    """

    interests: Interests = Field(default_factory=list)
    history: list[PreviewHistory] = Field(default_factory=list, max_length=20)
    parameters: dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(default=6, ge=1, le=20)
    #: Complete short lists with popular courses, as learners see them.
    fill: bool = True


class PreviewEntry(BaseModel):
    course_id: uuid.UUID
    slug: str
    title: str
    topic: str
    score: float
    reason: str
    details: dict[str, float]
    filled: bool


class PreviewResult(BaseModel):
    algorithm: str
    effective_algorithm: str
    fallback: str | None
    parameters: dict[str, Any]
    elapsed_ms: float
    metadata: dict[str, Any]
    catalogue_size: int
    candidate_count: int
    entries: list[PreviewEntry]
