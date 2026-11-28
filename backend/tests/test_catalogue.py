"""Public catalogue: visibility, French full-text search, filters and sorting."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ClientFactory
from tests.helpers import build_course, make_instructor, register

pytestmark = pytest.mark.anyio


async def _catalogue(client: AsyncClient, **params: str) -> list[str]:
    response = await client.get("/api/courses", params=params)
    assert response.status_code == 200, response.text
    return [item["title"] for item in response.json()["items"]]


@pytest.fixture
async def catalogue(client_factory: ClientFactory, db_session: AsyncSession) -> dict[str, Any]:
    async with client_factory() as author:
        await make_instructor(author, db_session)
        courses = {
            "python": await build_course(
                author,
                "Les bases de Python",
                summary="Variables, boucles et fonctions.",
                tags=("python", "programmation"),
            ),
            "recsys": await build_course(
                author,
                "Systèmes de recommandation",
                summary="Filtrage collaboratif et évaluation des recommandations.",
                topic="Intelligence artificielle",
                level="intermediate",
                tags=("recommandation",),
            ),
            "stats": await build_course(
                author,
                "Statistiques élémentaires",
                summary="Moyenne, médiane, écart-type.",
                topic="Mathématiques",
                tags=("100%_pratique",),
            ),
            "draft": await build_course(author, "Brouillon secret", publish=False),
        }
        archived = await build_course(author, "Ancien cours")
        await author.put(
            f"/api/studio/courses/{archived['id']}/status", json={"status": "archived"}
        )
        courses["archived"] = archived
        return courses


async def test_only_published_courses_are_listed(
    client: AsyncClient, catalogue: dict[str, Any]
) -> None:
    titles = await _catalogue(client)
    assert sorted(titles) == [
        "Les bases de Python",
        "Statistiques élémentaires",
        "Systèmes de recommandation",
    ]
    response = await client.get("/api/courses")
    item = response.json()["items"][0]
    assert item["enrolled"] is None  # anonymous visitor
    assert item["lesson_count"] == 2
    assert item["total_minutes"] == 20


async def test_hidden_courses_answer_404(client: AsyncClient, catalogue: dict[str, Any]) -> None:
    assert (await client.get(f"/api/courses/{catalogue['draft']['id']}")).status_code == 404
    response = await client.get(f"/api/courses/slug/{catalogue['python']['slug']}")
    assert response.status_code == 200
    assert response.json()["can_edit"] is False
    assert (await client.get("/api/courses/not-a-uuid")).status_code == 422


async def test_archived_course_visible_only_to_enrolled(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as author, client_factory() as lea, client_factory() as tom:
        await make_instructor(author, db_session)
        course = await build_course(author)
        await register(lea, "lea@example.com")
        await register(tom, "tom@example.com")
        await lea.put(f"/api/courses/{course['id']}/enrollment")
        await author.put(f"/api/studio/courses/{course['id']}/status", json={"status": "archived"})

        assert (await lea.get(f"/api/courses/{course['id']}")).status_code == 200
        assert (await tom.get(f"/api/courses/{course['id']}")).status_code == 404
        response = await tom.put(f"/api/courses/{course['id']}/enrollment")
        assert response.status_code == 409
        assert response.json()["code"] == "course_closed"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("recommandations", ["Systèmes de recommandation"]),  # French stemming
        ("systemes", ["Systèmes de recommandation"]),  # accent-insensitive
        ("ÉCART-TYPE", ["Statistiques élémentaires"]),  # case and accents
        ("pyth", ["Les bases de Python"]),  # partial word: title fallback
        ("filtrage -python", ["Systèmes de recommandation"]),  # websearch syntax
        ("%", []),  # LIKE wildcard is escaped, not "match everything"
        ("quantique", []),
    ],
)
async def test_search(
    client: AsyncClient, catalogue: dict[str, Any], query: str, expected: list[str]
) -> None:
    assert await _catalogue(client, q=query) == expected


async def test_filters_and_sort(client: AsyncClient, catalogue: dict[str, Any]) -> None:
    assert await _catalogue(client, topic="mathématiques") == ["Statistiques élémentaires"]
    assert await _catalogue(client, level="intermediate") == ["Systèmes de recommandation"]
    assert await _catalogue(client, tag="100%_pratique") == ["Statistiques élémentaires"]
    assert await _catalogue(client, sort="title") == [
        "Les bases de Python",
        "Statistiques élémentaires",
        "Systèmes de recommandation",
    ]
    assert (await client.get("/api/courses", params={"sort": "random"})).status_code == 422

    response = await client.get("/api/courses/topics")
    assert response.json() == ["Intelligence artificielle", "Mathématiques", "Programmation"]


async def test_pagination(client: AsyncClient, catalogue: dict[str, Any]) -> None:
    page = (await client.get("/api/courses", params={"limit": 2, "sort": "title"})).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2
    rest = (
        await client.get("/api/courses", params={"limit": 2, "offset": 2, "sort": "title"})
    ).json()
    assert [item["title"] for item in rest["items"]] == ["Systèmes de recommandation"]
