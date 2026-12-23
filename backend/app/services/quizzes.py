"""Quizzes: authoring in the studio, taking and grading for learners.

Grading is all-or-nothing per question: a question scores one point when
the chosen options are exactly the correct ones. Partial credit on
multiple-choice questions would reward ticking everything.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import messages
from app.core.errors import InvalidInputError
from app.models.activity import EventType
from app.models.course import Lesson, LessonKind, LessonProgress
from app.models.quiz import QuizAttempt, QuizOption, QuizQuestion
from app.models.user import User
from app.schemas.course import LessonDetail
from app.schemas.quiz import (
    DEFAULT_PASS_PERCENT,
    QuestionResult,
    QuizEdit,
    QuizQuestionView,
    QuizResult,
    QuizSubmission,
    QuizView,
    StudioQuiz,
    StudioQuizQuestion,
)
from app.services import events, learning, studio


async def load_questions(db: AsyncSession, lesson_id: uuid.UUID) -> Sequence[QuizQuestion]:
    return (
        await db.scalars(
            select(QuizQuestion)
            .options(selectinload(QuizQuestion.options))
            .where(QuizQuestion.lesson_id == lesson_id)
            .order_by(QuizQuestion.position)
        )
    ).all()


def _ensure_quiz(lesson: Lesson) -> None:
    if lesson.kind is not LessonKind.QUIZ:
        raise InvalidInputError(messages.NOT_A_QUIZ, code="not_a_quiz")


async def _attempt_count(db: AsyncSession, lesson_id: uuid.UUID) -> int:
    count = await db.scalar(
        select(func.count()).select_from(QuizAttempt).where(QuizAttempt.lesson_id == lesson_id)
    )
    return count or 0


# --- Studio ---------------------------------------------------------------------------


async def studio_quiz(db: AsyncSession, user: User, lesson_id: uuid.UUID) -> StudioQuiz:
    _module, lesson, _course = await studio.editable_lesson(db, user, lesson_id)
    _ensure_quiz(lesson)
    questions = await load_questions(db, lesson.id)
    return StudioQuiz(
        lesson_id=lesson.id,
        pass_percent=lesson.pass_percent
        if lesson.pass_percent is not None
        else DEFAULT_PASS_PERCENT,
        questions=[StudioQuizQuestion.model_validate(question) for question in questions],
        attempt_count=await _attempt_count(db, lesson.id),
    )


async def save_quiz(
    db: AsyncSession, user: User, lesson_id: uuid.UUID, data: QuizEdit
) -> StudioQuiz:
    """Replace the questions of a quiz with those the editor sends.

    Past attempts keep their answers and scores: they record what the
    learner was asked at the time, not the current version.
    """
    _module, lesson, _course = await studio.editable_lesson(db, user, lesson_id)
    _ensure_quiz(lesson)
    await db.execute(delete(QuizQuestion).where(QuizQuestion.lesson_id == lesson.id))
    for position, question in enumerate(data.questions, start=1):
        db.add(
            QuizQuestion(
                lesson_id=lesson.id,
                position=position,
                prompt=question.prompt,
                explanation=question.explanation,
                multiple=question.multiple,
                options=[
                    QuizOption(position=index, text=option.text, correct=option.correct)
                    for index, option in enumerate(question.options, start=1)
                ],
            )
        )
    lesson.pass_percent = data.pass_percent
    await db.commit()
    return await studio_quiz(db, user, lesson.id)


# --- Learners ----------------------------------------------------------------------------


async def _learner_results(
    db: AsyncSession, user: User, lesson_id: uuid.UUID
) -> tuple[int, int | None, bool]:
    """(attempts, best percent, passed at least once)."""
    attempts, best, passed = (
        await db.execute(
            select(
                func.count(),
                func.max(QuizAttempt.percent),
                func.coalesce(func.bool_or(QuizAttempt.passed), False),
            ).where(QuizAttempt.user_id == user.id, QuizAttempt.lesson_id == lesson_id)
        )
    ).one()
    return int(attempts), best, bool(passed)


async def quiz_view(db: AsyncSession, user: User, lesson: Lesson) -> QuizView:
    questions = await load_questions(db, lesson.id)
    attempts, best, passed = await _learner_results(db, user, lesson.id)
    return QuizView(
        pass_percent=lesson.pass_percent
        if lesson.pass_percent is not None
        else DEFAULT_PASS_PERCENT,
        questions=[QuizQuestionView.model_validate(question) for question in questions],
        attempts=attempts,
        best_percent=best,
        passed=passed,
    )


async def attach_quiz(db: AsyncSession, user: User, detail: LessonDetail) -> LessonDetail:
    """Complete a lesson's detail with its quiz, for quiz lessons."""
    if detail.kind is not LessonKind.QUIZ:
        return detail
    lesson = await db.get(Lesson, detail.id)
    if lesson is None:  # pragma: no cover - the detail was just built from it
        return detail
    return detail.model_copy(update={"quiz": await quiz_view(db, user, lesson)})


async def submit(
    db: AsyncSession, user: User, lesson_id: uuid.UUID, submission: QuizSubmission
) -> QuizResult:
    """Grade a submission; record it for enrolled learners.

    Authors previewing their course may try the quiz: they get the same
    feedback, but nothing is stored.
    """
    _module, lesson, course = await learning.lesson_with_course(db, lesson_id)
    enrollment = await learning.check_lesson_access(db, user, course)
    _ensure_quiz(lesson)
    questions = await load_questions(db, lesson.id)
    chosen = {answer.question_id: set(answer.option_ids) for answer in submission.answers}

    results: list[QuestionResult] = []
    for question in questions:
        valid = {option.id for option in question.options}
        correct = {option.id for option in question.options if option.correct}
        selected = chosen.get(question.id, set()) & valid  # unknown ids are ignored
        results.append(
            QuestionResult(
                question_id=question.id,
                correct=selected == correct,
                selected=sorted(selected, key=str),
                correct_options=[option.id for option in question.options if option.correct],
                explanation=question.explanation,
            )
        )

    score = sum(result.correct for result in results)
    max_score = len(results)
    percent = score * 100 // max_score if max_score else 0
    pass_percent = lesson.pass_percent if lesson.pass_percent is not None else DEFAULT_PASS_PERCENT
    passed = max_score > 0 and percent >= pass_percent

    course_progress = None
    recorded = enrollment is not None
    if recorded:
        db.add(
            QuizAttempt(
                user_id=user.id,
                lesson_id=lesson.id,
                score=score,
                max_score=max_score,
                percent=percent,
                passed=passed,
                answers={
                    str(key): [str(value) for value in values] for key, values in chosen.items()
                },
            )
        )
        events.record(
            db,
            EventType.QUIZ_SUBMITTED,
            user=user,
            course_id=course.id,
            lesson_id=lesson.id,
            data={"score": score, "max_score": max_score, "percent": percent, "passed": passed},
        )
        progress = await db.get(LessonProgress, (user.id, lesson.id))
        already_completed = progress is not None and progress.completed_at is not None
        if passed and not already_completed:
            await db.flush()
            course_progress = await learning.set_lesson_completion(
                db, user, lesson.id, completed=True, automatic=True
            )
        else:
            await db.commit()

    attempts, best, _passed_once = (
        await _learner_results(db, user, lesson.id) if recorded else (0, None, False)
    )
    return QuizResult(
        score=score,
        max_score=max_score,
        percent=percent,
        pass_percent=pass_percent,
        passed=passed,
        recorded=recorded,
        questions=results,
        attempts=attempts,
        best_percent=best,
        course_progress=course_progress,
    )
