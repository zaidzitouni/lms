"""Recommendations through the API: learners, similar courses, the lab."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import EventType, LearningEvent
from app.models.user import UserRole
from app.recommenders import semantic
from tests.conftest import ClientFactory
from tests.helpers import build_course, make_instructor, register, set_role
from tests.test_recommenders import FakeEncoder

pytestmark = pytest.mark.anyio


@pytest.fixture
async def platform(
    client_factory: ClientFactory, db_session: AsyncSession
) -> AsyncIterator[dict[str, Any]]:
    """Four published courses by one instructor; a learner; an administrator."""
    async with (
        client_factory() as author,
        client_factory() as learner,
        client_factory() as admin,
        client_factory() as other,
    ):
        await make_instructor(author, db_session)
        courses = {
            "python": await build_course(
                author, "Les bases de Python", lessons=("Variables", "Boucles"), tags=("python",)
            ),
            "data": await build_course(
                author,
                "Python pour les données",
                lessons=("Tableaux pandas", "Graphiques"),
                topic="Données",
                tags=("python", "pandas"),
            ),
            "network": await build_course(
                author,
                "Réseaux informatiques",
                lessons=("Adressage IP", "Routage"),
                topic="Réseaux",
                tags=("réseau", "tcp"),
            ),
            "linux": await build_course(
                author,
                "Administration Linux",
                lessons=("Shell", "Droits"),
                topic="Systèmes",
                tags=("linux",),
            ),
        }
        await build_course(author, "Brouillon pandas", publish=False, tags=("pandas",))
        await register(learner, "lea@example.com", display_name="Léa Petit")
        await register(other, "tom@example.com", display_name="Tom Roux")
        await register(admin, "admin@example.com", display_name="Alex Admin")
        await set_role(db_session, "admin@example.com", UserRole.ADMIN)
        yield {
            "author": author,
            "learner": learner,
            "other": other,
            "admin": admin,
            "courses": courses,
        }


def titles(body: dict[str, Any]) -> list[str]:
    return [item["course"]["title"] for item in body["items"]]


async def test_learner_without_profile_gets_popular_courses(platform: dict[str, Any]) -> None:
    other, learner, courses = platform["other"], platform["learner"], platform["courses"]
    await other.put(f"/api/courses/{courses['linux']['id']}/enrollment")
    body = (await learner.get("/api/recommendations?limit=3")).json()
    assert body["algorithm"] == "tfidf"
    assert body["effective_algorithm"] == "popular"
    assert body["fallback"] == "Profil vide : aucun intérêt déclaré ni cours suivi."
    assert titles(body)[0] == "Administration Linux"
    assert body["items"][0]["reason"] == "Suivi par 1 apprenant"
    assert "Brouillon pandas" not in titles(body)  # drafts are never recommended


async def test_interests_and_history_personalise(
    platform: dict[str, Any], db_session: AsyncSession
) -> None:
    learner, courses = platform["learner"], platform["courses"]
    response = await learner.patch("/api/me", json={"interests": ["réseaux"]})
    assert response.status_code == 200
    body = (await learner.get("/api/recommendations?limit=2")).json()
    assert body["fallback"] is None
    assert body["items"][0]["course"]["title"] == "Réseaux informatiques"
    assert body["items"][0]["reason"] == "Parce que vous vous intéressez à « réseaux »"
    assert body["items"][0]["filled"] is False
    assert body["items"][1]["filled"] is True  # nothing else matches: completed by popularity

    # Once enrolled, the course disappears and its neighbours come forward.
    await learner.put(f"/api/courses/{courses['python']['id']}/enrollment")
    body = (await learner.get("/api/recommendations?limit=3")).json()
    assert "Les bases de Python" not in titles(body)
    reasons = {item["course"]["title"]: item["reason"] for item in body["items"]}
    assert reasons["Python pour les données"] == (
        "Proche de « Les bases de Python », que vous suivez"
    )

    shown = (
        await db_session.scalars(
            select(LearningEvent).where(LearningEvent.type == EventType.RECOMMENDATIONS_SHOWN)
        )
    ).all()
    assert len(shown) == 2
    assert shown[-1].data["surface"] == "dashboard"
    assert shown[-1].data["course_ids"] == [str(item["course"]["id"]) for item in body["items"]]
    assert shown[-1].data["algorithm"] == "tfidf"


async def test_authors_do_not_get_their_own_courses(platform: dict[str, Any]) -> None:
    author = platform["author"]
    await author.patch("/api/me", json={"interests": ["python"]})
    body = (await author.get("/api/recommendations")).json()
    assert body["items"] == []  # every published course is hers


async def test_clicks_are_recorded(platform: dict[str, Any], db_session: AsyncSession) -> None:
    learner, course = platform["learner"], platform["courses"]["data"]
    response = await learner.post(
        "/api/recommendations/clicks",
        json={
            "course_id": course["id"],
            "algorithm": "tfidf",
            "position": 1,
            "surface": "dashboard",
        },
    )
    assert response.status_code == 204
    event = (
        await db_session.scalars(
            select(LearningEvent).where(LearningEvent.type == EventType.RECOMMENDATION_CLICKED)
        )
    ).one()
    assert str(event.course_id) == course["id"]
    assert event.data == {"surface": "dashboard", "algorithm": "tfidf", "position": 1}
    missing = await learner.post(
        "/api/recommendations/clicks",
        json={
            "course_id": "00000000-0000-4000-8000-000000000000",
            "algorithm": "tfidf",
            "position": 0,
            "surface": "similar",
        },
    )
    assert missing.status_code == 404


async def test_similar_courses(platform: dict[str, Any], client: AsyncClient) -> None:
    courses = platform["courses"]
    body = (await client.get(f"/api/courses/{courses['python']['id']}/similar")).json()
    assert [item["title"] for item in body["items"]] == ["Python pour les données"]
    assert body["items"][0]["enrolled"] is None  # anonymous visitor
    lonely = (await client.get(f"/api/courses/{courses['linux']['id']}/similar")).json()
    assert lonely["items"] == []
    missing = await client.get("/api/courses/00000000-0000-4000-8000-000000000000/similar")
    assert missing.status_code == 404


# --- Lab -----------------------------------------------------------------------------


async def test_lab_is_for_administrators(platform: dict[str, Any]) -> None:
    assert (await platform["learner"].get("/api/recommenders")).status_code == 403
    assert (await platform["author"].get("/api/recommenders")).status_code == 403
    body = (await platform["admin"].get("/api/recommenders")).json()
    assert len(body["algorithms"]) == 13
    assert [f["id"] for f in body["families"]][:2] == ["baselines", "content"]
    assert body["settings"] == {"algorithm": "tfidf", "parameters": {}, "updated_at": None}
    assert body["model"]["state"] in {"not_installed", "not_prepared"}
    embeddings = next(a for a in body["algorithms"] if a["id"] == "embeddings")
    assert embeddings["available"] is False
    mmr = next(a for a in body["algorithms"] if a["id"] == "tfidf_mmr")
    assert mmr["parameters"]["lambda"]["default"] == 0.7
    assert mmr["parameters"]["profile_source"]["choices"][0] == {
        "value": "both",
        "label": "Intérêts et historique",
    }


async def test_algorithm_sources(platform: dict[str, Any]) -> None:
    body = (await platform["admin"].get("/api/recommenders/bm25")).json()
    paths = [source["path"] for source in body["sources"]]
    assert paths[0] == "app/recommenders/bm25.py"
    assert "Okapi BM25" in body["sources"][0]["content"]
    assert (await platform["admin"].get("/api/recommenders/..%2Fmain")).status_code == 404


async def test_preview_on_a_composed_profile(platform: dict[str, Any]) -> None:
    admin, courses = platform["admin"], platform["courses"]
    response = await admin.post(
        "/api/recommenders/tfidf_mmr/preview",
        json={
            "interests": ["pandas"],
            "history": [{"course_id": courses["python"]["id"], "relation": "completed"}],
            "parameters": {"lambda": 0.5},
            "limit": 3,
            "fill": False,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["parameters"] == {"profile_source": "both", "lambda": 0.5, "candidate_pool": 30}
    assert body["catalogue_size"] == 4 and body["candidate_count"] == 3
    assert body["entries"][0]["title"] == "Python pour les données"
    assert body["entries"][0]["slug"] == courses["data"]["slug"]
    assert {"mmr", "interest_similarity", "history_similarity"} <= set(
        body["entries"][0]["details"]
    )

    bad = await admin.post(
        "/api/recommenders/tfidf_mmr/preview", json={"parameters": {"lambda": 3}}
    )
    assert bad.status_code == 422
    assert bad.json()["detail"] == "« λ (pertinence / diversité) » doit être compris entre 0 et 1."
    unknown = await admin.post("/api/recommenders/nope/preview", json={})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Algorithme de recommandation inconnu."


async def test_platform_setting_changes_what_learners_get(platform: dict[str, Any]) -> None:
    admin, learner = platform["admin"], platform["learner"]
    response = await admin.put(
        "/api/recommenders/settings",
        json={"algorithm": "random", "parameters": {"seed": 0}},
    )
    assert response.status_code == 200
    assert response.json()["parameters"] == {}  # equal to the default: not stored
    body = (await learner.get("/api/recommendations?limit=4")).json()
    assert body["algorithm"] == body["effective_algorithm"] == "random"
    assert body["items"][0]["reason"] == "Choisi au hasard (méthode de référence)"
    refused = await admin.put("/api/recommenders/settings", json={"algorithm": "embeddings"})
    assert refused.status_code == 422
    assert refused.json()["code"] == "model_not_ready"


async def test_semantic_model_lifecycle(platform: dict[str, Any]) -> None:
    admin = platform["admin"]
    encoder = FakeEncoder(ready=False)
    semantic.use_encoder(encoder)
    try:
        assert (await admin.get("/api/recommenders/model")).json()["state"] == "not_prepared"
        prepared = (await admin.post("/api/recommenders/model/prepare")).json()
        assert prepared["state"] == "ready"
        body = (
            await admin.post(
                "/api/recommenders/embeddings/preview",
                json={"interests": ["données"], "limit": 2, "fill": False},
            )
        ).json()
        assert body["fallback"] is None
        assert body["metadata"] == {"model": "fake-encoder"}
        assert body["entries"][0]["title"] == "Python pour les données"
        saved = await admin.put("/api/recommenders/settings", json={"algorithm": "embeddings"})
        assert saved.status_code == 200
    finally:
        semantic.use_encoder(None)
