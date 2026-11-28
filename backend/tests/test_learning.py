"""Enrolment, lesson access and progress."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Enrollment
from tests.conftest import ClientFactory
from tests.helpers import build_course, lesson_ids, make_instructor, register

pytestmark = pytest.mark.anyio


@pytest.fixture
async def course(client_factory: ClientFactory, db_session: AsyncSession) -> dict[str, Any]:
    async with client_factory() as author:
        await make_instructor(author, db_session)
        return await build_course(author, lessons=("Un", "Deux", "Trois"))


async def test_enrolment_is_idempotent(
    client: AsyncClient, db_session: AsyncSession, course: dict[str, Any]
) -> None:
    await register(client)
    url = f"/api/courses/{course['id']}/enrollment"
    first = await client.put(url)
    second = await client.put(url)
    assert first.status_code == second.status_code == 200
    assert first.json()["enrolled_at"] == second.json()["enrolled_at"]
    count = await db_session.scalar(select(func.count()).select_from(Enrollment))
    assert count == 1

    detail = (await client.get(f"/api/courses/{course['id']}")).json()
    assert detail["enrolled"] is True
    assert detail["progress"]["total_lessons"] == 3

    assert (await client.delete(url)).status_code == 204
    assert (await client.delete(url)).status_code == 204  # also idempotent
    assert (await client.get("/api/me/courses")).json() == []


async def test_anonymous_cannot_enrol(client: AsyncClient, course: dict[str, Any]) -> None:
    assert (await client.put(f"/api/courses/{course['id']}/enrollment")).status_code == 401


async def test_lessons_require_enrolment(client: AsyncClient, course: dict[str, Any]) -> None:
    await register(client)
    first = lesson_ids(course)[0]
    response = await client.get(f"/api/lessons/{first}")
    assert response.status_code == 403
    assert response.json()["code"] == "not_enrolled"

    await client.put(f"/api/courses/{course['id']}/enrollment")
    lesson = (await client.get(f"/api/lessons/{first}")).json()
    assert lesson["body"] == "Contenu : Un"
    assert lesson["previous_lesson_id"] is None
    assert lesson["next_lesson_id"] == lesson_ids(course)[1]
    assert lesson["completed"] is False


async def test_draft_lessons_are_hidden(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as author, client_factory() as learner:
        await make_instructor(author, db_session)
        draft = await build_course(author, publish=False)
        await register(learner, "lea@example.com")
        lesson = lesson_ids(draft)[0]
        assert (await learner.get(f"/api/lessons/{lesson}")).status_code == 404
        assert (await learner.put(f"/api/courses/{draft['id']}/enrollment")).status_code == 404

        # The author can preview, but has no progress to record.
        preview = await author.get(f"/api/lessons/{lesson}")
        assert preview.status_code == 200
        assert preview.json()["completed"] is None
        response = await author.put(f"/api/lessons/{lesson}/progress", json={"completed": True})
        assert response.status_code == 403


async def test_progress_and_completion_milestone(
    client: AsyncClient, course: dict[str, Any]
) -> None:
    await register(client)
    await client.put(f"/api/courses/{course['id']}/enrollment")
    one, two, three = lesson_ids(course)

    progress = (await client.put(f"/api/lessons/{one}/progress", json={"completed": True})).json()
    assert (progress["completed_lessons"], progress["percent"]) == (1, 33)
    assert progress["completed_at"] is None

    # Marking twice does not double-count.
    progress = (await client.put(f"/api/lessons/{one}/progress", json={"completed": True})).json()
    assert progress["completed_lessons"] == 1

    await client.put(f"/api/lessons/{two}/progress", json={"completed": True})
    progress = (await client.put(f"/api/lessons/{three}/progress", json={"completed": True})).json()
    assert progress["percent"] == 100
    finished_at = progress["completed_at"]
    assert finished_at is not None

    # Un-ticking lowers the percentage but keeps the milestone.
    progress = (await client.put(f"/api/lessons/{two}/progress", json={"completed": False})).json()
    assert progress["completed_lessons"] == 2
    assert progress["completed_at"] == finished_at

    mine = (await client.get("/api/me/courses")).json()
    assert len(mine) == 1
    assert mine[0]["course"]["id"] == course["id"]
    assert mine[0]["progress"]["completed_lessons"] == 2

    detail = (await client.get(f"/api/courses/{course['id']}")).json()
    completed = [lesson["completed"] for lesson in detail["modules"][0]["lessons"]]
    assert completed == [True, False, True]


async def test_progress_payload_is_validated(client: AsyncClient, course: dict[str, Any]) -> None:
    await register(client)
    await client.put(f"/api/courses/{course['id']}/enrollment")
    response = await client.put(
        f"/api/lessons/{lesson_ids(course)[0]}/progress", json={"completed": "peut-être"}
    )
    assert response.status_code == 422
    assert (
        response.json()["errors"][0]["message"]
        == "Une valeur booléenne (vrai ou faux) est attendue."
    )
