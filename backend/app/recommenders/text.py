"""Course documents and words.

A course becomes one text for the content-based methods. The title counts
twice (it is short and chosen with care); then the topic, the tags, the
summary, the description and the titles of its modules and lessons. The
original project used the title, topic, tags and description; module and
lesson titles are added here because they describe what is actually taught.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

#: Common French (and a few English) words that carry no topic.
STOP_WORDS = frozenset(
    """
    a au aux avec ce ces cet cette dans de des du elle elles en et eux il ils je la le les
    leur leurs lui ma mais me meme mes moi mon ne nos notre nous on ou par pas pour qu que
    qui sa se ses son sur ta te tes toi ton tu un une vos votre vous y est sont etre avoir
    fait faire plus tres tout tous toute toutes comme si sans sous entre afin ainsi aussi
    bien peu chaque cours lecon lecons module modules introduction partie
    the and of to in for is are with on at by an be this that from
    """.split()  # noqa: SIM905 - a word list is easier to read than a list literal
)

_WORD = re.compile(r"[a-z0-9][a-z0-9+#]*")


def fold(text: str) -> str:
    """Lower case, without accents: "Réseaux" -> "reseaux"."""
    text = text.lower().replace("œ", "oe").replace("æ", "ae").replace("’", "'")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def tokens(text: str) -> list[str]:
    """Words of a text, folded, without stop words and one-letter words.

    ``c++`` and ``c#`` survive as words: they are course topics.
    """
    return [w for w in _WORD.findall(fold(text)) if len(w) > 1 and w not in STOP_WORDS]


def course_document(
    *,
    title: str,
    topic: str,
    tags: Iterable[str],
    summary: str,
    description: str,
    outline: Iterable[str] = (),
) -> str:
    parts = [title, title, topic, " ".join(tags), summary, description, " ".join(outline)]
    return "\n".join(part for part in parts if part)
