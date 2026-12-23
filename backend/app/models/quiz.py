"""Quizzes: a lesson of kind ``quiz`` holds ordered questions with options.

A question is single-choice (exactly one correct option) or multiple-choice
(one or more). A learner's submission is an *attempt*; attempts are kept,
with the answers as given, so that a later change of the quiz by its author
never rewrites a past result.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.course import Lesson


class QuizQuestion(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_questions"

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    #: Shown after an attempt, whatever the answer: why the right answer is right.
    explanation: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    multiple: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    lesson: Mapped[Lesson] = relationship(back_populates="questions", lazy="raise")
    options: Mapped[list[QuizOption]] = relationship(
        back_populates="question",
        order_by="QuizOption.position",
        cascade="all, delete-orphan",
        lazy="raise",
    )


class QuizOption(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_options"

    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quiz_questions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    question: Mapped[QuizQuestion] = relationship(back_populates="options", lazy="raise")


class QuizAttempt(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        Index("ix_quiz_attempts_user_lesson", "user_id", "lesson_id"),
        CheckConstraint("score >= 0 AND score <= max_score", name="score_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    max_score: Mapped[int] = mapped_column(Integer, nullable=False)
    percent: Mapped[int] = mapped_column(Integer, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    #: {question id: [chosen option ids]}, as submitted.
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
