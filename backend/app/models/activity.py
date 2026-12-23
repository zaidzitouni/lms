"""What learners do: the event log and the state derived from it.

Two kinds of tables live here:

* ``learning_events`` is an **append-only log**: one row per thing that
  happened (a lesson opened, a video watched, a course joined...). Rows are
  never updated. Analytics and, later, the recommenders read it; the
  retention job deletes rows older than ``EVENT_RETENTION_DAYS``.
* ``video_watch``, ``course_favorites`` and ``lesson_feedback`` hold the
  **current state** needed to serve pages quickly (where to resume a video,
  whether a course is a favourite). They are updated in the same transaction
  as the event that changes them.

When an account is deleted, its state rows go with it (cascade) while its
events are kept with ``user_id`` set to NULL: anonymous activity that still
counts in totals but can no longer be attributed to anyone.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, enum_column


class EventType(StrEnum):
    LESSON_VIEWED = "lesson_viewed"
    DOCUMENT_OPENED = "document_opened"
    VIDEO_WATCHED = "video_watched"
    LESSON_COMPLETED = "lesson_completed"
    LESSON_UNCOMPLETED = "lesson_uncompleted"
    COURSE_ENROLLED = "course_enrolled"
    COURSE_LEFT = "course_left"
    COURSE_FAVORITED = "course_favorited"
    COURSE_UNFAVORITED = "course_unfavorited"
    LESSON_FEEDBACK = "lesson_feedback"
    CATALOGUE_SEARCHED = "catalogue_searched"
    QUIZ_SUBMITTED = "quiz_submitted"
    RECOMMENDATIONS_SHOWN = "recommendations_shown"
    RECOMMENDATION_CLICKED = "recommendation_clicked"


class LearningEvent(Base):
    __tablename__ = "learning_events"
    __table_args__ = (
        Index("ix_learning_events_course_time", "course_id", "occurred_at"),
        Index("ix_learning_events_user_time", "user_id", "occurred_at"),
        Index("ix_learning_events_type_time", "type", "occurred_at"),
    )

    # A plain increasing integer: compact, ordered, cheap to index for a
    # table that grows by many rows per learner and per day.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    #: Server time. Client clocks are wrong often enough not to be trusted.
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
    type: Mapped[EventType] = mapped_column(
        enum_column(EventType, "event_type", length=40), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE")
    )
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE")
    )
    #: Details that depend on the type (watched segments, search text...).
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default="{}", default=dict
    )


class VideoWatch(Base):
    """Which seconds of a video a learner has watched, and where they stopped."""

    __tablename__ = "video_watch"
    __table_args__ = (
        CheckConstraint("watched_seconds >= 0", name="watched_non_negative"),
        CheckConstraint("last_position_seconds >= 0", name="position_non_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    #: Merged, sorted, non-overlapping [start, end) intervals in whole seconds.
    intervals: Mapped[list[list[int]]] = mapped_column(JSONB, nullable=False, default=list)
    watched_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_position_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CourseFavorite(Base):
    __tablename__ = "course_favorites"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LessonFeedback(Base):
    """ "Was this lesson useful?" One answer per learner and lesson."""

    __tablename__ = "lesson_feedback"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    useful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
