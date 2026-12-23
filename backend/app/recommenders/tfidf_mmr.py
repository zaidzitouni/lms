"""TF-IDF followed by MMR: lexical relevance, then diversity (see ``mmr.py``)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, Ranking
from .tfidf import lexical_space
from .vectors import rank_in_space


class TfidfMMR:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        return rank_in_space(
            context,
            lexical_space(context),
            algorithm="tfidf_mmr",
            limit=limit,
            parameters=parameters,
            mmr=True,
        )
