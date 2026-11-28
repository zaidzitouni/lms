"""French translation of Pydantic validation errors.

FastAPI returns validation failures (HTTP 422) with Pydantic's messages,
which are in English ("Field required", "String should have at least 3
characters", ...). This module turns each structured Pydantic error into a
French sentence, using the error's machine-readable ``type`` and its
``ctx`` (context) values rather than parsing the English text.

Pydantic error types are documented at
https://docs.pydantic.dev/latest/errors/validation_errors/
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel

#: Context values passed to a message builder (``min_length``, ``ge``, ...).
Context = Mapping[str, Any]


class FieldError(BaseModel):
    """One invalid input, as returned to API clients."""

    location: str  # "body", "query", "path", "header" or "cookie"
    field: str  # dotted path inside that location, e.g. "lessons.0.title"
    message: str  # French, ready to display
    type: str  # Pydantic error type, for programmatic handling


def format_number(value: Any) -> str:
    """Format a number the French way: decimal comma, no useless ``.0``."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).replace(".", ",")


def _plural(count: Any, singular: str, plural: str) -> str:
    """French plural rule: 0 and 1 take the singular."""
    try:
        return singular if abs(float(count)) < 2 else plural
    except (TypeError, ValueError):
        return plural


def _characters(n: Any) -> str:
    return f"{format_number(n)} {_plural(n, 'caractère', 'caractères')}"


def _items(n: Any) -> str:
    return f"{format_number(n)} {_plural(n, 'élément', 'éléments')}"


def _value_error(ctx: Context) -> str:
    """Errors raised by our own validators (``raise ValueError("...")``).

    Our validators already raise French messages; Pydantic stores the
    original exception in ``ctx["error"]``. ``EmailStr`` failures are also
    reported as ``value_error``, with an English ``reason`` from the
    email-validator library, which we replace.
    """
    if "reason" in ctx:
        return "L’adresse e-mail est invalide."
    error = ctx.get("error")
    return str(error) if error else "La valeur est invalide."


def _expected(ctx: Context) -> str:
    # Pydantic renders choices as "'a', 'b' or 'c'"; translate the conjunction.
    return str(ctx.get("expected", "")).replace(" or ", " ou ")


#: Message builder for each Pydantic error type.
MESSAGES: dict[str, Callable[[Context], str]] = {
    # Presence and structure
    "missing": lambda ctx: "Ce champ est obligatoire.",
    "extra_forbidden": lambda ctx: "Ce champ n’est pas autorisé.",
    "json_invalid": lambda ctx: "Le corps de la requête n’est pas un JSON valide.",
    "model_type": lambda ctx: "Un objet est attendu.",
    "model_attributes_type": lambda ctx: "Un objet est attendu.",
    "dict_type": lambda ctx: "Un objet est attendu.",
    "list_type": lambda ctx: "Une liste est attendue.",
    # Strings
    "string_type": lambda ctx: "Une chaîne de caractères est attendue.",
    "string_too_short": lambda ctx: (
        "Ce champ ne peut pas être vide."
        if ctx.get("min_length") == 1
        else f"Ce champ doit contenir au moins {_characters(ctx.get('min_length'))}."
    ),
    "string_too_long": lambda ctx: (
        f"Ce champ doit contenir au plus {_characters(ctx.get('max_length'))}."
    ),
    "string_pattern_mismatch": lambda ctx: "Le format de ce champ est invalide.",
    # Collections
    "too_short": lambda ctx: f"Au moins {_items(ctx.get('min_length'))} requis.",
    "too_long": lambda ctx: f"Au plus {_items(ctx.get('max_length'))} autorisés.",
    # Numbers
    "int_type": lambda ctx: "Un nombre entier est attendu.",
    "int_parsing": lambda ctx: "Un nombre entier est attendu.",
    "int_from_float": lambda ctx: "Un nombre entier est attendu.",
    "float_type": lambda ctx: "Un nombre est attendu.",
    "float_parsing": lambda ctx: "Un nombre est attendu.",
    "finite_number": lambda ctx: "Le nombre doit être fini.",
    "greater_than": lambda ctx: f"La valeur doit être supérieure à {format_number(ctx['gt'])}.",
    "greater_than_equal": lambda ctx: (
        f"La valeur doit être supérieure ou égale à {format_number(ctx['ge'])}."
    ),
    "less_than": lambda ctx: f"La valeur doit être inférieure à {format_number(ctx['lt'])}.",
    "less_than_equal": lambda ctx: (
        f"La valeur doit être inférieure ou égale à {format_number(ctx['le'])}."
    ),
    "multiple_of": lambda ctx: (
        f"La valeur doit être un multiple de {format_number(ctx['multiple_of'])}."
    ),
    # Booleans, choices, identifiers
    "bool_type": lambda ctx: "Une valeur booléenne (vrai ou faux) est attendue.",
    "bool_parsing": lambda ctx: "Une valeur booléenne (vrai ou faux) est attendue.",
    "enum": lambda ctx: f"Valeur non autorisée. Valeurs possibles : {_expected(ctx)}.",
    "literal_error": lambda ctx: f"Valeur non autorisée. Valeurs possibles : {_expected(ctx)}.",
    "uuid_type": lambda ctx: "Un identifiant (UUID) est attendu.",
    "uuid_parsing": lambda ctx: "L’identifiant (UUID) est invalide.",
    "url_parsing": lambda ctx: "L’adresse web est invalide.",
    "url_scheme": lambda ctx: "Le protocole de l’adresse web n’est pas autorisé.",
    # Dates and times
    "datetime_type": lambda ctx: "Une date et une heure sont attendues.",
    "datetime_parsing": lambda ctx: "La date et l’heure sont invalides (format ISO 8601 attendu).",
    "datetime_from_date_parsing": lambda ctx: (
        "La date et l’heure sont invalides (format ISO 8601 attendu)."
    ),
    "timezone_aware": lambda ctx: "Le fuseau horaire est obligatoire.",
    "date_type": lambda ctx: "Une date est attendue.",
    "date_parsing": lambda ctx: "La date est invalide (format AAAA-MM-JJ attendu).",
    "date_from_datetime_parsing": lambda ctx: "La date est invalide (format AAAA-MM-JJ attendu).",
    # Custom validators
    "value_error": _value_error,
    "assertion_error": _value_error,
}

FALLBACK_MESSAGE = "La valeur est invalide."


def translate_message(error_type: str, ctx: Context | None) -> str:
    """Return the French message for one Pydantic error type."""
    builder = MESSAGES.get(error_type)
    if builder is None:
        return FALLBACK_MESSAGE
    try:
        return builder(ctx or {})
    except (KeyError, TypeError, ValueError):
        # A context value had an unexpected shape: stay helpful, never crash.
        return FALLBACK_MESSAGE


def translate_errors(errors: Sequence[Mapping[str, Any]]) -> list[FieldError]:
    """Translate the list returned by ``RequestValidationError.errors()``.

    Each error's ``loc`` is a tuple such as ``("body", "lessons", 0, "title")``.
    The first element is the request part; the rest is the path to the field.
    """
    translated: list[FieldError] = []
    for error in errors:
        loc = tuple(error.get("loc", ()))
        location = str(loc[0]) if loc else "body"
        field = ".".join(str(part) for part in loc[1:])
        translated.append(
            FieldError(
                location=location,
                field=field,
                message=translate_message(str(error.get("type", "")), error.get("ctx")),
                type=str(error.get("type", "")),
            )
        )
    return translated
