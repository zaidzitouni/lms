"""The recommender package on hand-made catalogues (no database)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

import numpy as np
import pytest

from app.recommenders import semantic
from app.recommenders.base import Context, HistoryEntry, Item, ModelUnavailable, Profile
from app.recommenders.parameters import InvalidParameters
from app.recommenders.registry import FAMILIES, REGISTRY, SPECS
from app.recommenders.service import UnknownAlgorithm, check_parameters, recommend
from app.recommenders.text import course_document, tokens

NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)


def item(
    id_: str,
    title: str,
    text: str = "",
    *,
    topic: str = "",
    tags: tuple[str, ...] = (),
    learners: int = 0,
    ages: tuple[float, ...] = (),
    useful: int = 0,
    not_useful: int = 0,
    days: int = 10,
) -> Item:
    return Item(
        id=id_,
        title=title,
        document=course_document(title=title, topic=topic, tags=tags, summary="", description=text),
        topic=topic,
        tags=tags,
        published_at=NOW - timedelta(days=days),
        learners=learners,
        enrolment_ages_days=ages,
        useful=useful,
        not_useful=not_useful,
    )


CATALOGUE = (
    item(
        "a",
        "Les bases de Python",
        "Variables, boucles et fonctions.",
        tags=("python",),
        learners=12,
    ),
    item(
        "b",
        "Python pour les données",
        "Analyser des tableaux avec pandas.",
        tags=("python", "pandas"),
        learners=8,
    ),
    item(
        "c",
        "Réseaux informatiques",
        "Routage, protocoles TCP/IP, adressage.",
        tags=("réseau",),
        learners=3,
    ),
    item("d", "Administration Linux", "Shell, droits, services et paquets.", learners=5),
    item(
        "e",
        "Pandas avancé",
        "Tableaux, jointures et agrégations avec pandas.",
        tags=("pandas",),
        learners=1,
    ),
)


def context(
    interests: tuple[str, ...] = (),
    history: tuple[HistoryEntry, ...] = (),
    exclude: frozenset[str] = frozenset(),
    items: tuple[Item, ...] = CATALOGUE,
    seed: int = 0,
) -> Context:
    return Context(
        tuple(sorted(items, key=lambda i: i.id)),
        Profile(interests=interests, history=history, exclude=exclude, seed=seed),
        NOW,
    )


def ids(result: Any, ctx: Context) -> list[str]:
    return [ctx.items[entry.index].id for entry in result.entries]


# --- Registry and parameters -----------------------------------------------------------


def test_registry_is_complete() -> None:
    families = {family.id for family in FAMILIES}
    assert len(REGISTRY) == len(SPECS) == 13
    original = {
        "popular",
        "jaccard",
        "tfidf",
        "tfidf_mmr",
        "embeddings",
        "embeddings_mmr",
        "hybrid_content_mmr",
    }
    assert {spec.id for spec in SPECS if spec.original} == original
    for spec in SPECS:
        assert spec.family in families
        assert check_parameters(spec.id, None) is not None  # defaults are valid
        for path, source in spec.read_sources():
            assert path.startswith("app/recommenders/") and source


@pytest.mark.parametrize(
    ("parameters", "message"),
    [
        ({"colour": 1}, "Paramètre inconnu"),
        ({"lambda": 2}, "doit être compris entre 0 et 1"),
        ({"lambda": True}, "doit être un nombre"),
        ({"candidate_pool": 2.5}, "nombre entier"),
        ({"profile_source": "everything"}, "Valeur non prise en charge"),
    ],
)
def test_parameters_are_checked(parameters: dict[str, Any], message: str) -> None:
    with pytest.raises(InvalidParameters, match=message):
        check_parameters("tfidf_mmr", parameters)


def test_pool_must_hold_k_and_unknown_algorithm() -> None:
    with pytest.raises(InvalidParameters, match="au moins égal à K"):
        recommend("tfidf_mmr", context(("python",)), limit=5, parameters={"candidate_pool": 3})
    with pytest.raises(UnknownAlgorithm):
        recommend("magic", context())


# --- Guarantees of the service -------------------------------------------------------------


@pytest.mark.parametrize("algorithm", [spec.id for spec in SPECS if not spec.semantic])
def test_never_recommends_excluded_or_twice(algorithm: str) -> None:
    ctx = context(("python", "pandas"), (HistoryEntry("a", 1.0),), frozenset({"a", "b"}))
    result = recommend(algorithm, ctx, limit=5)
    got = ids(result, ctx)
    assert "a" not in got and "b" not in got
    assert len(got) == len(set(got)) == 3  # filled up to every candidate


def test_empty_profile_falls_back_to_popularity_and_says_why() -> None:
    ctx = context()
    result = recommend("tfidf", ctx, limit=3)
    assert result.effective_algorithm == "popular"
    assert result.fallback == "Profil vide : aucun intérêt déclaré ni cours suivi."
    assert ids(result, ctx) == ["a", "b", "d"]
    assert result.entries[0].reason == "Suivi par 12 apprenants"


def test_filling_is_marked_and_can_be_turned_off() -> None:
    ctx = context(("réseau",))
    full = recommend("tfidf", ctx, limit=3)
    assert ids(full, ctx)[0] == "c"
    assert len(full.entries) == 3 and full.filled == {ctx.index["a"], ctx.index["b"]}
    alone = recommend("tfidf", ctx, limit=3, fill=False)
    assert ids(alone, ctx) == ["c"] and not alone.filled


def test_same_input_same_output() -> None:
    ctx = context(("python",))
    assert ids(recommend("tfidf", ctx), ctx) == ids(recommend("tfidf", ctx), ctx)


# --- Baselines ---------------------------------------------------------------------------


def test_popularity_ties_break_by_id() -> None:
    tied = (item("y", "Y", learners=2), item("x", "X", learners=2), item("z", "Z", learners=9))
    ctx = context(items=tied)
    assert ids(recommend("popular", ctx, limit=3), ctx) == ["z", "x", "y"]


def test_random_is_stable_per_learner_and_seed() -> None:
    first = recommend("random", context(seed=1), limit=5)
    again = recommend("random", context(seed=1), limit=5)
    other_seed = recommend("random", context(seed=1), limit=5, parameters={"seed": 7})
    ctx = context()
    assert ids(first, ctx) == ids(again, ctx)
    assert sorted(ids(first, ctx)) == ["a", "b", "c", "d", "e"]
    assert ids(first, ctx) != ids(other_seed, ctx)


def test_newest_first() -> None:
    fresh = (item("old", "Ancien", days=300), item("new", "Nouveau", days=0))
    ctx = context(items=fresh)
    result = recommend("newest", ctx, limit=2)
    assert ids(result, ctx) == ["new", "old"]
    assert result.entries[0].reason == "Publié aujourd’hui"
    assert result.entries[1].reason == "Publié il y a 300 jours"


def test_trending_favours_recent_enrolments() -> None:
    courses = (
        item("old", "Ancien succès", learners=50, ages=(40.0,) * 50),
        item("hot", "En vogue", learners=10, ages=(1.0,) * 10),
        item("calm", "Calme", learners=1, ages=(29.0,)),
    )
    ctx = context(items=courses)
    result = recommend("trending", ctx, limit=3, fill=False)
    assert ids(result, ctx) == ["hot", "calm"]  # "old" is outside the 30-day window
    assert result.entries[0].reason == "10 inscriptions ces 30 derniers jours"
    # A recent enrolment weighs 0.5^(1/7); one four weeks old, 0.5^(29/7).
    assert result.entries[0].score == pytest.approx(10 * 0.5 ** (1 / 7))
    quiet = context(items=(item("x", "X"),))
    assert recommend("trending", quiet).fallback == "Aucune inscription ces 30 derniers jours."


def test_best_rated_does_not_trust_one_vote() -> None:
    courses = (
        item("one", "Un seul avis", useful=1),
        item("many", "Beaucoup d’avis", useful=95, not_useful=5),
        item("bad", "Peu utile", useful=2, not_useful=8),
    )
    ctx = context(items=courses)
    result = recommend("best_rated", ctx, limit=3)
    assert ids(result, ctx) == ["many", "one", "bad"]
    assert result.entries[0].reason == "95 % d’avis « utile » (100 avis)"
    prior = 98 / 111
    assert result.entries[1].score == pytest.approx((1 + 5 * prior) / (1 + 5))


def test_jaccard_names_shared_words() -> None:
    ctx = context(("pandas",))
    result = recommend("jaccard", ctx, limit=2, fill=False)
    # Both courses have 5 distinct words, one of them "pandas": a tie, broken by id.
    assert ids(result, ctx) == ["b", "e"]
    assert result.entries[0].score == pytest.approx(1 / 5)
    assert result.entries[0].reason == "Mots en commun : pandas"


# --- Content-based -------------------------------------------------------------------------


def test_tfidf_explains_with_the_closest_interest() -> None:
    ctx = context(("réseaux", "pandas"))
    result = recommend("tfidf", ctx, limit=3, fill=False)
    assert ids(result, ctx)[0] in {"e", "c"}
    reasons = {ctx.items[e.index].id: e.reason for e in result.entries}
    assert reasons["c"] == "Parce que vous vous intéressez à « réseaux »"
    assert reasons["e"] == "Parce que vous vous intéressez à « pandas »"


def test_history_alone_recommends_neighbours_of_past_courses() -> None:
    ctx = context(
        ("réseaux",),
        (HistoryEntry("e", 2.0, "avez terminé"),),
        frozenset({"e"}),
    )
    result = recommend("tfidf", ctx, limit=1, parameters={"profile_source": "history"})
    assert ids(result, ctx) == ["b"]
    assert result.entries[0].reason == "Proche de « Pandas avancé », que vous avez terminé"
    nothing = recommend("tfidf", context(("python",)), parameters={"profile_source": "history"})
    assert nothing.fallback == "Aucun cours suivi, terminé ou mis en favori pour l’instant."


def test_words_unknown_to_the_catalogue_fall_back() -> None:
    result = recommend("tfidf", context(("astronomie",)))
    assert result.fallback == "Aucun cours du catalogue ne correspond à ce profil."


def test_bm25_saturates_repetitions() -> None:
    courses = (
        item("spam", "Routage", "routage " * 60 + "et beaucoup d’autres choses " * 20),
        item("focus", "Routage IP", "Le routage des paquets IP."),
        item("other", "Cuisine", "Recettes."),
    )
    ctx = context(("routage",), items=courses)
    result = recommend("bm25", ctx, limit=2, fill=False)
    scores = {ctx.items[e.index].id: e.score for e in result.entries}
    # 62 occurrences against 3: plain counts would give 20 times more;
    # saturation and length normalisation leave a gap of about 10 %.
    assert scores["spam"] == 1.0  # normalised by the best candidate
    assert 0.85 < scores["focus"] < 1.0
    # With k1 = 0 only presence counts: a tie, broken by id.
    binary = recommend("bm25", ctx, limit=2, fill=False, parameters={"k1": 0})
    assert ids(binary, ctx) == ["focus", "spam"]
    assert [e.score for e in binary.entries] == [1.0, 1.0]


def test_mmr_with_lambda_one_is_plain_relevance_and_lower_diversifies() -> None:
    courses = (
        *CATALOGUE,
        item("f", "Pandas pour débuter", "Tableaux avec pandas.", tags=("pandas",)),
        item("g", "Python et réseaux", "Sockets Python, protocoles TCP/IP.", tags=("python",)),
    )
    ctx = context(("pandas", "réseaux"), items=courses)
    plain = ids(recommend("tfidf", ctx, limit=3, fill=False), ctx)
    same = ids(recommend("tfidf_mmr", ctx, limit=3, fill=False, parameters={"lambda": 1}), ctx)
    assert plain == same
    diverse = recommend("tfidf_mmr", ctx, limit=3, fill=False, parameters={"lambda": 0.3})
    topics = ids(diverse, ctx)
    assert "c" in topics or "g" in topics  # a network course gets in
    assert all("mmr" in entry.details for entry in diverse.entries)


def test_lsa_relates_words_that_appear_together() -> None:
    # "routeur" never appears with the learner's word, but both co-occur with "réseau".
    courses = (
        item("n1", "Réseaux", "réseau routeur commutateur"),
        item("n2", "Câblage", "réseau câble prise"),
        item("n3", "Routage", "routeur protocole table"),
        item("k1", "Cuisine", "recette four sauce"),
        item("k2", "Pâtisserie", "recette four pâte"),
    )
    ctx = context(("câble",), items=courses, exclude=frozenset({"n2"}))
    lexical = recommend("tfidf", ctx, limit=3, fill=False)
    assert lexical.fallback  # no candidate contains "câble"
    latent = recommend("lsa", ctx, limit=2, fill=False, parameters={"components": 2})
    assert latent.fallback is None
    assert ids(latent, ctx)[0] in {"n1", "n3"}
    assert latent.metadata == {"components": 2}
    tiny = context(("python",), items=CATALOGUE[:2])
    assert recommend("lsa", tiny).fallback == (
        "Catalogue trop petit pour LSA : il faut au moins trois cours."
    )


# --- Embeddings with a fake encoder ----------------------------------------------------------


class FakeEncoder:
    """Maps a few synonyms to the same axis: enough to test "by meaning"."""

    name = "fake-encoder"
    AXES: ClassVar[dict[str, int]] = {
        "pandas": 0,
        "donnees": 0,
        "tableaux": 0,
        "reseau": 1,
        "reseaux": 1,
        "routage": 1,
        "tcp": 1,
        "python": 2,
        "linux": 3,
        "shell": 3,
    }

    def __init__(self, ready: bool = True) -> None:
        self.ready = ready

    def status(self) -> semantic.ModelStatus:
        return semantic.ModelStatus("ready" if self.ready else "not_prepared", self.name, "test")

    def prepare(self) -> semantic.ModelStatus:
        self.ready = True
        return self.status()

    def encode(self, texts: list[str]) -> semantic.Matrix:
        if not self.ready:
            raise ModelUnavailable("Le modèle sémantique n’est pas prêt.")
        vectors = np.zeros((len(texts), 5), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in tokens(text):
                vectors[row, self.AXES.get(word, 4)] += 1
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return (vectors / np.where(lengths == 0, 1, lengths)).astype(np.float32)


@pytest.fixture
def fake_encoder() -> Any:
    encoder = FakeEncoder()
    semantic.use_encoder(encoder)
    yield encoder
    semantic.use_encoder(None)


def test_embeddings_match_by_meaning(fake_encoder: FakeEncoder) -> None:
    ctx = context(("données",))  # the word appears in no course text but "b"'s title
    result = recommend("embeddings", ctx, limit=2, fill=False)
    assert result.fallback is None
    assert set(ids(result, ctx)) == {"b", "e"}
    assert result.metadata == {"model": "fake-encoder"}


def test_hybrid_with_alpha_one_follows_tfidf(fake_encoder: FakeEncoder) -> None:
    ctx = context(("pandas", "réseaux"))
    lexical = recommend("tfidf_mmr", ctx, limit=3, fill=False, parameters={"lambda": 1})
    hybrid = recommend(
        "hybrid_content_mmr", ctx, limit=3, fill=False, parameters={"alpha": 1, "lambda": 1}
    )
    assert ids(hybrid, ctx) == ids(lexical, ctx)
    assert {"lexical", "semantic", "mmr"} <= set(hybrid.entries[0].details)


def test_model_states_explain_the_fallback(fake_encoder: FakeEncoder) -> None:
    class NotInstalled(FakeEncoder):
        def status(self) -> semantic.ModelStatus:
            return semantic.ModelStatus("not_installed", self.name, "test")

    semantic.use_encoder(NotInstalled())
    result = recommend("embeddings", context(("pandas",)))
    assert result.fallback == "Le modèle sémantique n’est pas installé (make install-semantic)."


def test_model_not_ready_falls_back(fake_encoder: FakeEncoder) -> None:
    fake_encoder.ready = False
    result = recommend("embeddings_mmr", context(("pandas",)))
    assert result.effective_algorithm == "popular"
    assert result.fallback == semantic.NOT_READY["not_prepared"]
