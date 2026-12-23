"""Okapi BM25: the ranking function of search engines.

Like TF-IDF, BM25 rewards rare words, but it treats repetition and length
more carefully. A word's contribution grows with its count in the course,
then *saturates* (``k1``): a course mentioning "réseau" twenty times is not
twenty times more relevant. And long courses are not favoured merely for
containing more words (``b`` controls this length normalisation)::

    BM25(q, d) = Σ_{t ∈ q} idf(t) · tf(t, d) · (k1 + 1)
                 / (tf(t, d) + k1 · (1 − b + b · |d| / avgdl))
    idf(t)     = ln(1 + (N − df(t) + 0.5) / (df(t) + 0.5))

Each interest is one query; each course of the history contributes a query
made of its title, topic and tags, weighted like in ``vectors.py``. Scores
are divided by the best candidate's, so the best match reads 1.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer

from .base import Context, NotApplicable, Ranking
from .lexical import lexical_index
from .text import tokens
from .vectors import EPSILON, Relevance, dot, empty_profile_message, rank_relevance


@dataclass(frozen=True)
class BM25Index:
    vectorizer: CountVectorizer
    #: Term counts, courses x words.
    counts: sparse.csr_matrix
    idf: NDArray[np.float64]
    lengths: NDArray[np.float64]

    def scores(self, query: str, k1: float, b: float) -> NDArray[np.float64]:
        """BM25 of every course for one query."""
        terms = self.vectorizer.transform([query])
        if terms.nnz == 0:
            return np.zeros(self.counts.shape[0])
        columns = terms.indices
        query_counts = terms.data.astype(np.float64)
        tf = self.counts[:, columns].toarray().astype(np.float64)
        average = float(self.lengths.mean()) or 1.0
        denominator = tf + k1 * (1 - b + b * self.lengths[:, None] / average)
        numerator = self.idf[columns] * tf * (k1 + 1)
        # With k1 = 0 a course without the word gives 0 / 0: it scores 0.
        per_term = np.divide(
            numerator, denominator, out=np.zeros_like(numerator), where=denominator > 0
        )
        return np.asarray(per_term @ query_counts, dtype=np.float64)


@lru_cache(maxsize=4)
def bm25_index(documents: tuple[str, ...]) -> BM25Index | None:
    vectorizer = CountVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False)
    try:
        counts = vectorizer.fit_transform(documents).tocsr()
    except ValueError:
        return None
    n = counts.shape[0]
    df = np.bincount(counts.indices, minlength=counts.shape[1]).astype(np.float64)
    idf = np.log(1 + (n - df + 0.5) / (df + 0.5))
    lengths = np.asarray(counts.sum(axis=1), dtype=np.float64).ravel()
    return BM25Index(vectorizer, counts, idf, lengths)


class BM25:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        index = bm25_index(context.documents)
        if index is None:
            raise NotApplicable("Le catalogue ne contient aucun mot exploitable.")
        k1, b = float(parameters["k1"]), float(parameters["b"])
        source = str(parameters["profile_source"])
        interests = context.profile.interests if source in ("both", "interests") else ()
        history = context.history if source in ("both", "history") else []
        if not interests and not history:
            raise NotApplicable(empty_profile_message(source))

        n = len(context.items)
        by_interest = (
            np.column_stack([index.scores(interest, k1, b) for interest in interests])
            if interests
            else np.zeros((n, 0))
        )
        queries = [
            " ".join([context.items[i].title, context.items[i].topic, *context.items[i].tags])
            for i, _ in history
        ]
        by_history = (
            np.column_stack([index.scores(query, k1, b) for query in queries])
            if history
            else np.zeros((n, 0))
        )
        weights = np.array([entry.weight for _, entry in history], dtype=np.float64)
        raw = by_interest.sum(axis=1) + by_history @ weights
        best = max((raw[i] for i in context.candidates), default=0.0)
        scores = raw / best if best > EPSILON else np.zeros(n)

        relevance = Relevance(
            scores=scores,
            by_interest=by_interest,
            by_history=by_history,
            interests=tuple(interests),
            history_indices=[i for i, _ in history],
            history_relations=[entry.relation for _, entry in history],
        )
        # BM25 has no vectors of its own; the lab's similarity uses TF-IDF.
        lexical = lexical_index(context.documents)
        matrix = lexical.matrix if lexical is not None else index.counts

        def similarity(rows: list[int], columns: list[int]) -> NDArray[np.float64]:
            return dot(matrix[rows], matrix[columns])

        return rank_relevance(
            context,
            relevance,
            similarity,
            algorithm="bm25",
            limit=limit,
            parameters=parameters,
            mmr=False,
            metadata={"best_raw_score": float(best)},
        )
