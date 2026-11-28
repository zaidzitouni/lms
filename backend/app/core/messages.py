"""Catalogue of every user-facing message produced by the backend.

All text shown to users is in French and lives here, so wording stays
consistent and can be reviewed in one place. Code refers to the constants,
never to string literals.

Conventions:
* complete sentences ending with a period;
* typographic apostrophe (’);
* messages never reveal internal details (stack traces, SQL, file paths).
"""

from typing import Final

# --- Generic HTTP errors ------------------------------------------------------
BAD_REQUEST: Final = "La requête est invalide."
UNAUTHENTICATED: Final = "Vous devez être connecté pour accéder à cette ressource."
FORBIDDEN: Final = "Vous n’avez pas les droits nécessaires pour effectuer cette action."
NOT_FOUND: Final = "La ressource demandée est introuvable."
METHOD_NOT_ALLOWED: Final = "Cette méthode n’est pas autorisée pour cette adresse."
CONFLICT: Final = "Cette action entre en conflit avec l’état actuel des données."
PAYLOAD_TOO_LARGE: Final = "La requête est trop volumineuse."
UNSUPPORTED_MEDIA_TYPE: Final = "Le format envoyé n’est pas pris en charge."
TOO_MANY_REQUESTS: Final = "Trop de requêtes. Veuillez patienter avant de réessayer."
INTERNAL_ERROR: Final = "Une erreur interne est survenue. Veuillez réessayer plus tard."
SERVICE_UNAVAILABLE: Final = "Le service est temporairement indisponible."

# --- Validation ---------------------------------------------------------------
VALIDATION_FAILED: Final = "Certaines données envoyées sont invalides."

# --- Health -------------------------------------------------------------------
DATABASE_UNAVAILABLE: Final = "La base de données est momentanément indisponible."


#: Default French message for each HTTP status code, used when the framework
#: itself raises an error (unknown route, wrong method, ...).
DEFAULT_BY_STATUS: Final[dict[int, str]] = {
    400: BAD_REQUEST,
    401: UNAUTHENTICATED,
    403: FORBIDDEN,
    404: NOT_FOUND,
    405: METHOD_NOT_ALLOWED,
    409: CONFLICT,
    413: PAYLOAD_TOO_LARGE,
    415: UNSUPPORTED_MEDIA_TYPE,
    422: VALIDATION_FAILED,
    429: TOO_MANY_REQUESTS,
    500: INTERNAL_ERROR,
    503: SERVICE_UNAVAILABLE,
}
