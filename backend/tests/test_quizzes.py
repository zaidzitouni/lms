"""Quizzes: authoring rules, grading, attempts, completion; course ownership."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import EventType, LearningEvent
from app.models.quiz import QuizAttempt
from app.models.user import User, UserRole
from tests.conftest import ClientFactory
from tests.helpers import build_course, make_instructor, register, set_role

pytestmark = pytest.mark.anyio

QUIZ: dict[str, Any] = {
    "pass_percent": 50,
    "questions": [
        {
            "prompt": "Quel mot-clé définit une fonction en Python ?",
            "explanation": "« def » introduit une fonction.",
            "options": [{"text": "def", "correct": True}, {"text": "function"}, {"text": "fn"}],
        },
        {
            "prompt": "Lesquels sont des types numériques ?",
            "multiple": True,
            "options": [
                {"text": "int", "correct": True},
                {"text": "float", "correct": True},
                {"text": "str"},
            ],
        },
    ],
}


async def add_quiz(author: AsyncClient, course: dict[str, Any], quiz: dict[str, Any] | None) -> str:
    module_id = course["modules"][0]["id"]
    tree = (
        await author.post(
            f"/api/studio/modules/{module_id}/lessons",
            json={"title": "Quiz final", "kind": "quiz", "body": "Vérifiez vos acquis."},
        )
    ).json()
    lesson_id = str(tree["modules"][0]["lessons"][-1]["id"])
    if quiz is not None:
        response = await author.put(f"/api/studio/lessons/{lesson_id}/quiz", json=quiz)
        assert response.status_code == 200, response.text
    return lesson_id


@pytest.fixture
async def setup(
    client_factory: ClientFactory, db_session: AsyncSession
) -> AsyncIterator[dict[str, Any]]:
    async with client_factory() as author, client_factory() as learner:
        await make_instructor(author, db_session)
        course = await build_course(author, lessons=("Un",))
        quiz = await add_quiz(author, course, QUIZ)
        await register(learner, "lea@example.com")
        await learner.put(f"/api/courses/{course['id']}/enrollment")
        studio = (await author.get(f"/api/studio/lessons/{quiz}/quiz")).json()
        yield {
            "author": author,
            "learner": learner,
            "course": course,
            "quiz": quiz,
            "studio": studio,
        }


def answers(studio: dict[str, Any], *choices: list[str]) -> dict[str, Any]:
    """Answer each question with the options whose text is listed."""
    result = []
    for question, texts in zip(studio["questions"], choices, strict=False):
        ids = [option["id"] for option in question["options"] if option["text"] in texts]
        result.append({"question_id": question["id"], "option_ids": ids})
    return {"answers": result}


async def test_authoring_returns_answers_and_keeps_order(setup: dict[str, Any]) -> None:
    studio = setup["studio"]
    assert studio["pass_percent"] == 50
    assert studio["attempt_count"] == 0
    assert [question["prompt"][:4] for question in studio["questions"]] == ["Quel", "Lesq"]
    assert [option["text"] for option in studio["questions"][1]["options"]] == [
        "int",
        "float",
        "str",
    ]
    assert [option["correct"] for option in studio["questions"][0]["options"]] == [
        True,
        False,
        False,
    ]


@pytest.mark.parametrize(
    ("question", "message"),
    [
        ({"prompt": "Q", "options": [{"text": "a"}, {"text": "b"}]}, "au moins une bonne"),
        (
            {
                "prompt": "Q",
                "options": [{"text": "a", "correct": True}, {"text": "b", "correct": True}],
            },
            "exactement une bonne",
        ),
        ({"prompt": "Q", "options": [{"text": "a", "correct": True}]}, "Au moins 2 éléments"),
        (
            {"prompt": "Q", "options": [{"text": "Oui", "correct": True}, {"text": "oui"}]},
            "identiques",
        ),
    ],
)
async def test_authoring_rules(
    setup: dict[str, Any], question: dict[str, Any], message: str
) -> None:
    response = await setup["author"].put(
        f"/api/studio/lessons/{setup['quiz']}/quiz", json={"questions": [question]}
    )
    assert response.status_code == 422
    assert message in response.text


async def test_learners_never_see_the_answers(setup: dict[str, Any]) -> None:
    detail = (await setup["learner"].get(f"/api/lessons/{setup['quiz']}")).json()
    quiz = detail["quiz"]
    assert quiz["pass_percent"] == 50
    assert quiz["attempts"] == 0 and quiz["best_percent"] is None and quiz["passed"] is False
    assert "correct" not in str(quiz)
    assert quiz["questions"][1]["multiple"] is True


async def test_grading_is_all_or_nothing_per_question(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    url = f"/api/lessons/{setup['quiz']}/quiz/attempts"
    # First right; second only partly right (int without float): 1/2 = 50 %.
    result = (
        await setup["learner"].post(url, json=answers(setup["studio"], ["def"], ["int"]))
    ).json()
    assert (result["score"], result["max_score"], result["percent"]) == (1, 2, 50)
    assert result["passed"] is True and result["recorded"] is True
    first, second = result["questions"]
    assert first["correct"] is True and first["explanation"] == "« def » introduit une fonction."
    assert second["correct"] is False
    assert len(second["correct_options"]) == 2
    assert result["course_progress"]["completed_lessons"] == 1  # passing completes the lesson

    # A worse attempt later: the best result and the completion stay.
    result = (await setup["learner"].post(url, json={"answers": []})).json()
    assert (result["percent"], result["passed"], result["attempts"], result["best_percent"]) == (
        0,
        False,
        2,
        50,
    )
    detail = (await setup["learner"].get(f"/api/lessons/{setup['quiz']}")).json()
    assert detail["completed"] is True
    assert detail["quiz"]["passed"] is True

    events = list(
        await db_session.scalars(
            select(LearningEvent).where(LearningEvent.type == EventType.QUIZ_SUBMITTED)
        )
    )
    assert [event.data["percent"] for event in events] == [50, 0]
    completions = list(
        await db_session.scalars(
            select(LearningEvent).where(LearningEvent.type == EventType.LESSON_COMPLETED)
        )
    )
    assert [event.data for event in completions] == [{"automatic": True}]


async def test_unknown_options_are_ignored(setup: dict[str, Any]) -> None:
    studio = setup["studio"]
    other_question_option = studio["questions"][1]["options"][0]["id"]
    body = {
        "answers": [
            {"question_id": studio["questions"][0]["id"], "option_ids": [other_question_option]}
        ]
    }
    result = (
        await setup["learner"].post(f"/api/lessons/{setup['quiz']}/quiz/attempts", json=body)
    ).json()
    assert result["questions"][0]["selected"] == []
    assert result["score"] == 0


async def test_authors_can_try_without_recording(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    result = (
        await setup["author"].post(
            f"/api/lessons/{setup['quiz']}/quiz/attempts",
            json=answers(setup["studio"], ["def"], ["int", "float"]),
        )
    ).json()
    assert result["percent"] == 100 and result["recorded"] is False
    assert await db_session.scalar(select(QuizAttempt.id)) is None


async def test_editing_keeps_past_attempts(setup: dict[str, Any]) -> None:
    await setup["learner"].post(
        f"/api/lessons/{setup['quiz']}/quiz/attempts", json=answers(setup["studio"], ["def"])
    )
    single = {"questions": [QUIZ["questions"][0]]}
    studio = (
        await setup["author"].put(f"/api/studio/lessons/{setup['quiz']}/quiz", json=single)
    ).json()
    assert len(studio["questions"]) == 1
    assert studio["attempt_count"] == 1
    detail = (await setup["learner"].get(f"/api/lessons/{setup['quiz']}")).json()
    assert detail["quiz"]["attempts"] == 1


async def test_publication_needs_questions(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as author:
        await make_instructor(author, db_session)
        course = await build_course(author, lessons=("Un",), publish=False)
        await add_quiz(author, course, None)
        response = await author.put(
            f"/api/studio/courses/{course['id']}/status", json={"status": "published"}
        )
        assert response.status_code == 409
        assert response.json()["code"] == "quiz_empty"
        assert "« Quiz final »" in response.json()["detail"]


async def test_quiz_endpoints_reject_other_lessons(setup: dict[str, Any]) -> None:
    text_lesson = setup["course"]["modules"][0]["lessons"][0]["id"]
    response = await setup["author"].get(f"/api/studio/lessons/{text_lesson}/quiz")
    assert response.json()["code"] == "not_a_quiz"
    response = await setup["learner"].post(
        f"/api/lessons/{text_lesson}/quiz/attempts", json={"answers": []}
    )
    assert response.json()["code"] == "not_a_quiz"
    upload = await setup["author"].post(
        f"/api/studio/lessons/{setup['quiz']}/media/uploads",
        json={"filename": "a.pdf", "content_type": "application/pdf", "size_bytes": 10},
    )
    assert upload.json()["detail"] == "Seules les leçons vidéo et document acceptent un fichier."


async def test_ownership_transfer(
    setup: dict[str, Any], client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as admin, client_factory() as marc:
        await register(admin, "admin@example.com", display_name="Admin")
        await set_role(db_session, "admin@example.com", UserRole.ADMIN)
        await make_instructor(marc, db_session, "marc@example.com", display_name="Marc")
        marc_id = await db_session.scalar(select(User.id).where(User.email == "marc@example.com"))
        lea_id = await db_session.scalar(select(User.id).where(User.email == "lea@example.com"))
        url = f"/api/studio/courses/{setup['course']['id']}/owner"

        # Only administrators, and only towards an active instructor or admin.
        assert (await setup["author"].put(url, json={"owner_id": str(marc_id)})).status_code == 403
        response = await admin.put(url, json={"owner_id": str(lea_id)})
        assert response.json()["code"] == "invalid_owner"

        response = await admin.put(url, json={"owner_id": str(marc_id)})
        assert response.json()["owner"]["display_name"] == "Marc"
        assert (await marc.get(f"/api/studio/courses/{setup['course']['id']}")).status_code == 200
        assert (
            await setup["author"].get(f"/api/studio/courses/{setup['course']['id']}")
        ).status_code == 403
        # The previous author, now without courses, may delete their account.
        response = await setup["author"].request(
            "DELETE", "/api/me", json={"password": "Apprendre2026"}
        )
        assert response.status_code == 204
