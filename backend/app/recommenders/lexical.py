"""The TF-IDF index of the catalogue, shared by TF-IDF, MMR, LSA and hybrids.

TF-IDF weighs each word of a course by how often it appears in that course
(term frequency, here ``1 + log(tf)``) and how rare it is in the catalogue
(inverse document frequency). Words found everywhere ("python" in a Python
catalogue) weigh little; distinctive words weigh a lot. Single words and
pairs of consecutive words ("machine learning") are both features. Rows are
L2-normalised, so a dot product is a cosine similarity.

Building the index costs a few milliseconds per hundred courses; it is
cached on the exact tuple of documents, so it is rebuilt only when a course
is published, changed or withdrawn.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

from .text import tokens


@dataclass(frozen=True)
class LexicalIndex:
    vectorizer: TfidfVectorizer
    #: One L2-normalised row per course (sparse, courses x features).
    matrix: sparse.csr_matrix

    def embed(self, texts: list[str]) -> sparse.csr_matrix:
        return self.vectorizer.transform(texts)

    def vocabulary_size(self) -> int:
        return int(self.matrix.shape[1])


@lru_cache(maxsize=4)
def lexical_index(documents: tuple[str, ...]) -> LexicalIndex | None:
    """``None`` when the catalogue has no usable word at all."""
    vectorizer = TfidfVectorizer(
        tokenizer=tokens,
        token_pattern=None,
        lowercase=False,
        ngram_range=(1, 2),
        sublinear_tf=True,
        norm="l2",
        max_features=50_000,
        dtype=np.float64,
    )
    try:
        matrix = vectorizer.fit_transform(documents)
    except ValueError:  # empty vocabulary
        return None
    return LexicalIndex(vectorizer, matrix.tocsr())
