"""Ranking in a vector space, shared by TF-IDF, LSA and embeddings.

The three methods differ only in how they turn a text into a vector. Once
every course is a unit vector, the rest is the same:

1. **Profile.** Each declared interest is embedded on its own; each course
   of the learner's history contributes its own vector with a weight
   (enrolled 1, finished 2, favourite +0.5). The profile is the sum::

       p = Σ_interests v(interest) + Σ_history w_h · v(course_h)

2. **Relevance.** ``cos(v(course), p)`` for every candidate course.

3. **Explanation.** Because interests and history courses were kept apart,
   the reason can name the single interest or past course closest to each
   recommendation: "Parce que vous vous intéressez à « réseaux »", or
   "Proche de « Les bases de Python », que vous suivez".

4. **Optional MMR** to diversify, using the cosine between courses.

Matrices may be dense (embeddings, LSA) or sparse (TF-IDF); ``dot`` hides it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import sparse

from .base import Context, NotApplicable, Ranking, Scored, top_k
from .mmr import select_mmr

#: A dense NumPy matrix or a SciPy sparse matrix (SciPy has no usable types).
Vectors = Any
Array = NDArray[np.float64]

EPSILON = 1e-9
#: Below this cosine a course is not "related": LSA and embeddings give
#: almost every pair a tiny positive value, which is noise, not relevance.
MIN_RELEVANCE = 0.01


def dot(a: Vectors, b: Vectors) -> Array:
    """``a · bᵀ`` as a dense float64 array, whatever the storage."""
    product = a @ b.T
    if sparse.issparse(product):
        product = product.toarray()
    return np.asarray(product, dtype=np.float64)


@dataclass(frozen=True)
class Space:
    """Courses as unit vectors, and how to embed a new text the same way."""

    items: Vectors
    embed: Callable[[list[str]], Vectors]

    def similarity(self, rows: list[int], columns: list[int]) -> Array:
        return dot(self.items[rows], self.items[columns])


@dataclass(frozen=True)
class Relevance:
    """Everything ``rank_in_space`` computed, reusable by hybrids."""

    scores: Array
    #: cos(course, each interest): courses x interests.
    by_interest: Array
    #: cos(course, each history course): courses x history.
    by_history: Array
    interests: tuple[str, ...]
    history_indices: list[int]
    history_relations: list[str]


def empty_profile_message(source: str) -> str:
    return {
        "interests": "Aucun intérêt déclaré : complétez votre profil.",
        "history": "Aucun cours suivi, terminé ou mis en favori pour l’instant.",
    }.get(source, "Profil vide : aucun intérêt déclaré ni cours suivi.")


def relevance_in_space(context: Context, space: Space, source: str) -> Relevance:
    profile = context.profile
    interests = profile.interests if source in ("both", "interests") else ()
    history = context.history if source in ("both", "history") else []
    if not interests and not history:
        raise NotApplicable(empty_profile_message(source))

    n = len(context.items)
    history_indices = [index for index, _ in history]
    weights = np.array([entry.weight for _, entry in history], dtype=np.float64)

    dimension = space.items.shape[1]
    interest_sum: Array = np.zeros(dimension)
    history_sum: Array = np.zeros(dimension)
    by_interest: Array = np.zeros((n, 0))
    by_history: Array = np.zeros((n, 0))
    if interests:
        interest_vectors = space.embed(list(interests))
        by_interest = dot(space.items, interest_vectors)
        interest_sum = np.asarray(interest_vectors.sum(axis=0), dtype=np.float64).ravel()
    if history:
        past = space.items[history_indices]
        by_history = dot(space.items, past)
        history_sum = np.asarray(past.T @ weights, dtype=np.float64).ravel()

    # Relevance = cos(course, p) with p the weighted sum of the profile parts.
    # p · v(course) is a weighted sum of the cosines computed above, and
    # ‖p‖ is computed from p itself.
    profile_vector = interest_sum + history_sum
    length = float(np.linalg.norm(profile_vector))
    raw = by_interest.sum(axis=1) + by_history @ weights
    scores = raw / length if length > EPSILON else np.zeros(n)
    return Relevance(
        scores=np.clip(scores, 0.0, 1.0),
        by_interest=by_interest,
        by_history=by_history,
        interests=tuple(interests),
        history_indices=history_indices,
        history_relations=[entry.relation for _, entry in history],
    )


def explain(context: Context, relevance: Relevance, index: int) -> tuple[str, dict[str, float]]:
    """The interest or past course closest to the course, in French."""
    best_interest = (
        int(np.argmax(relevance.by_interest[index])) if relevance.by_interest.shape[1] else None
    )
    best_history = (
        int(np.argmax(relevance.by_history[index])) if relevance.by_history.shape[1] else None
    )
    interest_value = (
        float(relevance.by_interest[index, best_interest]) if best_interest is not None else 0.0
    )
    history_value = (
        float(relevance.by_history[index, best_history]) if best_history is not None else 0.0
    )
    details = {"interest_similarity": interest_value, "history_similarity": history_value}
    if best_interest is not None and interest_value >= history_value and interest_value > EPSILON:
        return f"Parce que vous vous intéressez à « {relevance.interests[best_interest]} »", details
    if best_history is not None and history_value > EPSILON:
        past = context.items[relevance.history_indices[best_history]]
        relation = relevance.history_relations[best_history]
        return f"Proche de « {past.title} », que vous {relation}", details
    return "Proche de votre profil", details


def rank_relevance(
    context: Context,
    relevance: Relevance,
    similarity: Callable[[list[int], list[int]], Array],
    *,
    algorithm: str,
    limit: int,
    parameters: Mapping[str, Any],
    mmr: bool,
    metadata: dict[str, Any] | None = None,
) -> Ranking:
    scores = relevance.scores
    ids = [item.id for item in context.items]
    positive = [i for i in context.candidates if scores[i] >= MIN_RELEVANCE]
    if not positive:
        raise NotApplicable("Aucun cours du catalogue ne correspond à ce profil.")
    if mmr:
        pool = top_k(scores.tolist(), positive, ids, int(parameters["candidate_pool"]))
        order, mmr_scores = select_mmr(pool, scores, similarity, limit, float(parameters["lambda"]))
    else:
        order, mmr_scores = top_k(scores.tolist(), positive, ids, limit), []
    entries = []
    for position, index in enumerate(order):
        reason, details = explain(context, relevance, index)
        if mmr_scores:
            details["mmr"] = mmr_scores[position]
        entries.append(Scored(index, float(scores[index]), reason, details))
    return Ranking(entries, algorithm, metadata or {})


def rank_in_space(
    context: Context,
    space: Space,
    *,
    algorithm: str,
    limit: int,
    parameters: Mapping[str, Any],
    mmr: bool = False,
    metadata: dict[str, Any] | None = None,
) -> Ranking:
    relevance = relevance_in_space(context, space, str(parameters["profile_source"]))
    return rank_relevance(
        context,
        relevance,
        space.similarity,
        algorithm=algorithm,
        limit=limit,
        parameters=parameters,
        mmr=mmr,
        metadata=metadata,
    )
