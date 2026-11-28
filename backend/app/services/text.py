"""Small text utilities shared by services."""

from __future__ import annotations

import re
import unicodedata

_NON_ALPHANUMERIC = re.compile(r"[^a-z0-9]+")


def slugify(value: str, *, max_length: int = 80) -> str:
    """Turn a French title into an URL-friendly slug.

    ``"Introduction à l’IA : les bases !"`` -> ``"introduction-a-l-ia-les-bases"``.
    Accents are removed by Unicode decomposition (``é`` -> ``e`` + accent,
    then the accent is dropped); ``œ`` and ``æ`` are expanded first because
    they do not decompose.
    """
    value = value.lower().replace("œ", "oe").replace("æ", "ae")
    ascii_only = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = _NON_ALPHANUMERIC.sub("-", ascii_only).strip("-")
    return slug[:max_length].rstrip("-") or "cours"


def like_pattern(term: str) -> str:
    """``%term%`` for (I)LIKE, with the user's ``%``, ``_`` and ``\\`` escaped.

    Without escaping, a search for "100%" or "a_b" would be interpreted as a
    wildcard pattern. Use with ``.ilike(pattern, escape="\\\\")``.
    """
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
