"""Recommender systems of the learning lab.

One module per algorithm, a few shared building blocks, and a registry that
is the only entry point used by the rest of the application::

    base.py        Item, Profile, Context, Ranking: what algorithms receive
                   and return. No database, no web framework.
    parameters.py  Declared, validated algorithm parameters.
    text.py        Course documents, tokens, French stop words.
    lexical.py     TF-IDF index of the catalogue (shared, cached).
    semantic.py    Sentence-embedding encoder (optional dependency).
    vectors.py     Ranking in a vector space: profile vector, cosine,
                   explanations. Shared by TF-IDF, LSA and embeddings.
    mmr.py         Maximal Marginal Relevance re-ranking.
    <algorithm>.py One file per algorithm (popular.py, tfidf.py, ...).
    registry.py    Names, descriptions, formulas, parameters, sources.
    service.py     Validation, fallback, filling, timing.

The package is pure: the catalogue and the learner's profile are loaded by
``app.services.recommendations`` and passed in. Every algorithm can thus be
tested on a hand-made catalogue of three courses.
"""
