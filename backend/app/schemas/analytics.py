"""Schemas of learning analytics (aggregates only: no individual learner)."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel

from app.models.course import LessonKind


class LessonStats(BaseModel):
    id: uuid.UUID
    title: str
    kind: LessonKind
    #: 1, 2, 3... across the whole course, in teaching order.
    order: int
    #: Distinct learners who opened the lesson.
    viewers: int
    #: Learners who completed it, and their share of enrolled learners. Read
    #: in order, these figures show where learners drop out.
    completions: int
    completion_rate: int
    #: Videos: average share watched by the learners who started it.
    average_watched_percent: int | None
    useful: int
    not_useful: int


class CourseAnalytics(BaseModel):
    course_id: uuid.UUID
    title: str
    enrolled: int
    completed: int
    completion_rate: int
    #: Average progress of enrolled learners, in percent.
    average_progress: int
    active_learners_7_days: int
    active_learners_30_days: int
    favorites: int
    lessons: list[LessonStats]


class Heatmap(BaseModel):
    """How many learners watched each part of a video."""

    lesson_id: uuid.UUID
    duration_seconds: int
    bucket_seconds: float
    learners: int
    counts: list[int]


class DailyActivity(BaseModel):
    day: date
    active_users: int
    events: int


class SearchStat(BaseModel):
    query: str
    count: int
    #: Searches that found nothing reveal what the catalogue lacks.
    without_results: int


class Overview(BaseModel):
    users: int
    published_courses: int
    enrollments: int
    completed_enrollments: int
    active_users_7_days: int
    daily_activity: list[DailyActivity]
    top_searches: list[SearchStat]
