"""Sentence embeddings and cosine similarity: matching by meaning.

Courses and interests are embedded by a multilingual Sentence Transformers
model (see ``semantic.py``) and ranked by cosine in that space (see
``vectors.py``). Finds "apprentissage automatique" for an interest in
"machine learning". Requires the optional model; slower than TF-IDF; and the
model reads only the first few hundred words of each course.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import semantic
from .base import Context, Ranking
from .vectors import Space, rank_in_space


def semantic_space(context: Context) -> Space:
    items = semantic.document_embeddings(context.documents)
    return Space(items, semantic.encoder().encode)


def model_metadata() -> dict[str, Any]:
    status = semantic.status()
    return {"model": status.model if status else None}


class Embeddings:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        return rank_in_space(
            context,
            semantic_space(context),
            algorithm="embeddings",
            limit=limit,
            parameters=parameters,
            metadata=model_metadata(),
        )
