"""Sentence embeddings followed by MMR: meaning, then diversity."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, Ranking
from .embeddings import model_metadata, semantic_space
from .vectors import rank_in_space


class EmbeddingsMMR:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        return rank_in_space(
            context,
            semantic_space(context),
            algorithm="embeddings_mmr",
            limit=limit,
            parameters=parameters,
            mmr=True,
            metadata=model_metadata(),
        )
