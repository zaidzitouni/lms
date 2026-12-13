"""Schemas of learner activity: video watching, favourites, feedback."""

from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.course import CourseProgress

#: [start, end] in seconds, as measured by the browser's video element.
Segment = Annotated[
    list[Annotated[float, Field(ge=0, le=86_400)]], Field(min_length=2, max_length=2)
]


class WatchReport(BaseModel):
    """What the player saw since its previous report.

    The browser sends one every 15 seconds of playback, and when the video
    is paused, sought, ended or left.
    """

    model_config = ConfigDict(extra="forbid")

    #: Identifies one sitting (one page view), to group reports in analytics.
    session_id: uuid.UUID
    #: Segments actually played since the previous report.
    segments: list[Segment] = Field(default_factory=list, max_length=50)
    #: Where the playhead is now, to resume there next time.
    position: float = Field(ge=0, le=86_400)
    ended: bool = False


class WatchState(BaseModel):
    watched_seconds: int
    duration_seconds: int | None
    #: Share of the video watched (``None`` when its duration is unknown).
    watched_percent: int | None
    last_position_seconds: int
    #: Whether the lesson is completed (it completes itself past the threshold).
    completed: bool
    #: Present when this report completed the lesson.
    course_progress: CourseProgress | None = None


class FavoriteState(BaseModel):
    favorite: bool


class FeedbackUpdate(BaseModel):
    """``true``: useful, ``false``: not useful, ``null``: withdraw the answer."""

    model_config = ConfigDict(extra="forbid")

    useful: bool | None


class FeedbackState(BaseModel):
    useful: bool | None
