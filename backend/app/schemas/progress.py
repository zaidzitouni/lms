"""Course progress, shared by the course and quiz schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CourseProgress(BaseModel):
    completed_lessons: int
    total_lessons: int
    percent: int = Field(ge=0, le=100)
    completed_at: datetime | None
