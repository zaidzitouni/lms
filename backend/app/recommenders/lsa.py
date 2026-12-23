"""Latent Semantic Analysis: topics learnt from the catalogue itself.

The TF-IDF matrix (courses x words) is factorised by a truncated singular
value decomposition into ``k`` latent dimensions. Words that keep appearing
together across courses ("réseau", "routage", "protocole") end up along the
same dimensions, so a course can match an interest without sharing its exact
words. Unlike sentence embeddings, LSA needs no downloaded model: it learns
only from the catalogue, which is also its limit, since a small catalogue
gives coarse topics.

The number of dimensions is at most the number of courses minus one.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize

from .base import Context, NotApplicable, Ranking
from .lexical import LexicalIndex, lexical_index
from .vectors import Space, rank_in_space


@lru_cache(maxsize=4)
def _lsa(documents: tuple[str, ...], components: int) -> tuple[TruncatedSVD, NDArray[np.float64]]:
    index = lexical_index(documents)
    if index is None:  # checked by the caller; keeps the type checker informed
        raise NotApplicable("Le catalogue ne contient aucun mot exploitable.")
    svd = TruncatedSVD(n_components=components, algorithm="arpack", random_state=0)
    items = normalize(svd.fit_transform(index.matrix))
    return svd, items


def lsa_space(context: Context, requested: int) -> tuple[Space, int]:
    index: LexicalIndex | None = lexical_index(context.documents)
    if index is None:
        raise NotApplicable("Le catalogue ne contient aucun mot exploitable.")
    components = min(requested, len(context.items) - 1, index.vocabulary_size() - 1)
    if components < 2:
        raise NotApplicable("Catalogue trop petit pour LSA : il faut au moins trois cours.")
    svd, items = _lsa(context.documents, components)

    def embed(texts: list[str]) -> NDArray[np.float64]:
        vectors: NDArray[np.float64] = normalize(svd.transform(index.embed(texts)))
        return vectors

    return Space(items, embed), components


class LSA:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        space, components = lsa_space(context, int(parameters["components"]))
        return rank_in_space(
            context,
            space,
            algorithm="lsa",
            limit=limit,
            parameters=parameters,
            metadata={"components": components},
        )
