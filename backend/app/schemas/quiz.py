"""Schemas of quizzes: authoring (with answers) and taking (without)."""

from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core import messages
from app.schemas.progress import CourseProgress

Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
OptionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
DEFAULT_PASS_PERCENT = 70

# --- Authoring (studio) ----------------------------------------------------------


class QuizOptionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: OptionText
    correct: bool = False


class QuizQuestionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: Prompt
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    #: Several correct answers (checkboxes) rather than one (radio buttons).
    multiple: bool = False
    options: list[QuizOptionEdit] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def _coherent(self) -> QuizQuestionEdit:
        correct = sum(option.correct for option in self.options)
        if correct == 0:
            raise ValueError(messages.QUIZ_NEEDS_CORRECT)
        if not self.multiple and correct != 1:
            raise ValueError(messages.QUIZ_SINGLE_NEEDS_ONE)
        texts = [option.text.casefold() for option in self.options]
        if len(set(texts)) != len(texts):
            raise ValueError(messages.QUIZ_DUPLICATE_OPTIONS)
        return self


class QuizEdit(BaseModel):
    """The whole quiz, replaced at once: the editor sends what it shows."""

    model_config = ConfigDict(extra="forbid")

    pass_percent: int = Field(default=DEFAULT_PASS_PERCENT, ge=0, le=100)
    questions: list[QuizQuestionEdit] = Field(max_length=50)


class StudioQuizOption(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    correct: bool


class StudioQuizQuestion(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prompt: str
    explanation: str
    multiple: bool
    options: list[StudioQuizOption]


class StudioQuiz(BaseModel):
    lesson_id: uuid.UUID
    pass_percent: int
    questions: list[StudioQuizQuestion]
    #: Attempts already submitted by learners (editing changes future results only).
    attempt_count: int


# --- Taking (learners) -------------------------------------------------------------


class QuizOptionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str


class QuizQuestionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prompt: str
    multiple: bool
    options: list[QuizOptionView]


class QuizView(BaseModel):
    """The quiz as a learner sees it: never which answers are correct."""

    pass_percent: int
    questions: list[QuizQuestionView]
    attempts: int
    best_percent: int | None
    passed: bool


class QuizAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID
    option_ids: list[uuid.UUID] = Field(max_length=8)


class QuizSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[QuizAnswer] = Field(max_length=50)


class QuestionResult(BaseModel):
    question_id: uuid.UUID
    correct: bool
    selected: list[uuid.UUID]
    correct_options: list[uuid.UUID]
    explanation: str


class QuizResult(BaseModel):
    score: int
    max_score: int
    percent: int
    pass_percent: int
    passed: bool
    #: False for an author trying their own quiz: nothing is stored.
    recorded: bool
    questions: list[QuestionResult]
    attempts: int
    best_percent: int | None
    #: Present when passing completed the lesson.
    course_progress: CourseProgress | None = None
