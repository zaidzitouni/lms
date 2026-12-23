"""TF-IDF and embeddings combined, then MMR.

Both representations score every course; the scores are mixed with a
weight α, and so are the similarities between courses used by MMR::

    relevance  = α · cos_TF-IDF + (1 − α) · cos_embeddings
    similarity = α · sim_TF-IDF + (1 − α) · sim_embeddings

Exact words and meaning complement each other: a precise technical term
counts, and so does a paraphrase. This is still a content-based hybrid; the
hybrids of step 10 also mix in what other learners did.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .base import Context, Ranking
from .embeddings import model_metadata, semantic_space
from .tfidf import lexical_space
from .vectors import Relevance, rank_relevance, relevance_in_space


class HybridContentMMR:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        alpha = float(parameters["alpha"])
        source = str(parameters["profile_source"])
        lexical, meaning = lexical_space(context), semantic_space(context)
        a = relevance_in_space(context, lexical, source)
        b = relevance_in_space(context, meaning, source)
        relevance = Relevance(
            scores=alpha * a.scores + (1 - alpha) * b.scores,
            by_interest=alpha * a.by_interest + (1 - alpha) * b.by_interest,
            by_history=alpha * a.by_history + (1 - alpha) * b.by_history,
            interests=a.interests,
            history_indices=a.history_indices,
            history_relations=a.history_relations,
        )

        def similarity(rows: list[int], columns: list[int]) -> NDArray[np.float64]:
            return alpha * lexical.similarity(rows, columns) + (1 - alpha) * meaning.similarity(
                rows, columns
            )

        ranking = rank_relevance(
            context,
            relevance,
            similarity,
            algorithm="hybrid_content_mmr",
            limit=limit,
            parameters=parameters,
            mmr=True,
            metadata=model_metadata(),
        )
        for entry in ranking.entries:
            entry.details["lexical"] = float(a.scores[entry.index])
            entry.details["semantic"] = float(b.scores[entry.index])
        return ranking
