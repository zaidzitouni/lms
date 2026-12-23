"""Algorithm parameters: declared once, shown in the lab, checked on use.

Each algorithm declares its parameters with bounds and a French label and
help text. The lab draws its form from these declarations, and the same
declarations validate what the lab, the platform settings or an evaluation
script send. An unknown name or a value out of bounds is refused with a
French message rather than silently clamped.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

ParameterKind = Literal["number", "integer", "choice"]


@dataclass(frozen=True, slots=True)
class Parameter:
    label: str
    help: str
    kind: ParameterKind
    default: float | int | str
    minimum: float | None = None
    maximum: float | None = None
    #: For ``choice``: value -> French label.
    choices: Mapping[str, str] = field(default_factory=dict)

    def describe(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "help": self.help,
            "kind": self.kind,
            "default": self.default,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "choices": [{"value": k, "label": v} for k, v in self.choices.items()],
        }


class InvalidParameters(ValueError):
    """The French message is shown as is."""


def number(label: str, help: str, default: float, minimum: float, maximum: float) -> Parameter:
    return Parameter(label, help, "number", default, minimum, maximum)


def integer(label: str, help: str, default: int, minimum: int, maximum: int) -> Parameter:
    return Parameter(label, help, "integer", default, minimum, maximum)


def choice(label: str, help: str, default: str, choices: Mapping[str, str]) -> Parameter:
    return Parameter(label, help, "choice", default, choices=choices)


def validate(
    declared: Mapping[str, Parameter], supplied: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Defaults completed by the supplied values, each checked."""
    supplied = dict(supplied or {})
    unknown = sorted(set(supplied) - set(declared))
    if unknown:
        raise InvalidParameters(f"Paramètre inconnu pour cet algorithme : {', '.join(unknown)}.")
    result: dict[str, Any] = {}
    for name, spec in declared.items():
        value = supplied.get(name, spec.default)
        if spec.kind == "choice":
            if value not in spec.choices:
                raise InvalidParameters(f"Valeur non prise en charge pour « {spec.label} ».")
        else:
            # bool is an int in Python: refuse it explicitly.
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise InvalidParameters(f"« {spec.label} » doit être un nombre.")
            if spec.kind == "integer":
                if isinstance(value, float) and not value.is_integer():
                    raise InvalidParameters(f"« {spec.label} » doit être un nombre entier.")
                value = int(value)
            low = spec.minimum if spec.minimum is not None else float("-inf")
            high = spec.maximum if spec.maximum is not None else float("inf")
            if not low <= value <= high:
                raise InvalidParameters(
                    f"« {spec.label} » doit être compris entre {_fmt(low)} et {_fmt(high)}."
                )
        result[name] = value
    return result


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value).replace(".", ",")


# --- Parameters shared by several algorithms ---------------------------------

PROFILE_SOURCE = choice(
    "Profil utilisé",
    "Ce que l’on sait de l’apprenant : ses intérêts déclarés, les cours qu’il suit, "
    "a terminés ou mis en favoris, ou les deux.",
    "both",
    {
        "both": "Intérêts et historique",
        "interests": "Intérêts déclarés seulement",
        "history": "Historique seulement",
    },
)

MMR_LAMBDA = number(
    "λ (pertinence / diversité)",
    "1 garde le classement par pertinence ; plus la valeur baisse, plus les cours "
    "trop semblables à ceux déjà retenus sont écartés.",
    0.7,
    0.0,
    1.0,
)

MMR_POOL = integer(
    "Candidats MMR",
    "MMR choisit parmi ce nombre de cours les plus pertinents (au moins K).",
    30,
    1,
    200,
)
