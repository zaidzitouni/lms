"""Maximal Marginal Relevance (Carbonell and Goldstein, 1998).

Ranking purely by relevance often returns near-duplicates: three variants of
the same Python course. MMR builds the list one course at a time, each time
taking the candidate with the best balance between its relevance and its
*novelty* with respect to the courses already chosen::

    MMR(i) = λ · relevance(i) − (1 − λ) · max_{j ∈ chosen} similarity(i, j)

λ = 1 is the plain relevance ranking; λ = 0 ignores relevance after the
first pick. MMR re-ranks; it needs a relevance score and a similarity
between courses, which the content-based methods provide.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from numpy.typing import NDArray

Similarity = Callable[[list[int], list[int]], NDArray[np.float64]]


def select_mmr(
    pool: Sequence[int],
    relevance: NDArray[np.float64],
    similarity: Similarity,
    limit: int,
    diversity_lambda: float,
) -> tuple[list[int], list[float]]:
    """Choose up to ``limit`` indices of ``pool``.

    ``pool`` must already be sorted by decreasing relevance, ties by id:
    ``np.argmax`` keeps the first maximum, so ties stay deterministic.
    Returns the chosen indices and their MMR scores at the time of choice.
    """
    remaining = list(pool)
    chosen: list[int] = []
    scores: list[float] = []
    while remaining and len(chosen) < limit:
        if chosen:
            redundancy = similarity(remaining, chosen).max(axis=1)
        else:
            redundancy = np.zeros(len(remaining))
        values = diversity_lambda * relevance[remaining] - (1 - diversity_lambda) * redundancy
        position = int(np.argmax(values))
        chosen.append(remaining.pop(position))
        scores.append(float(values[position]))
    return chosen, scores
