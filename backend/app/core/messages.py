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
FIELD_NOT_NULLABLE: Final = "Ce champ ne peut pas être vide."

# --- Health -------------------------------------------------------------------
DATABASE_UNAVAILABLE: Final = "La base de données est momentanément indisponible."
STORAGE_UNAVAILABLE: Final = (
    "Le stockage des fichiers est momentanément indisponible. Réessayez dans quelques instants."
)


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

# --- Accounts and authentication ---------------------------------------------
EMAIL_ALREADY_REGISTERED: Final = "Un compte existe déjà avec cette adresse e-mail."
INVALID_CREDENTIALS: Final = "Adresse e-mail ou mot de passe incorrect."
SESSION_EXPIRED: Final = "Votre session a expiré. Veuillez vous reconnecter."
ACCOUNT_DISABLED: Final = "Ce compte est désactivé. Contactez un administrateur."
CURRENT_PASSWORD_INVALID: Final = "Le mot de passe actuel est incorrect."
PASSWORD_SAME_AS_OLD: Final = "Le nouveau mot de passe doit être différent de l’actuel."
PASSWORD_CONTAINS_EMAIL: Final = "Le mot de passe ne doit pas contenir votre adresse e-mail."
PASSWORD_TOO_SIMPLE: Final = "Le mot de passe doit contenir au moins une lettre et un chiffre."
CSRF_FAILED: Final = "La vérification de sécurité a échoué. Rechargez la page et réessayez."
TOO_MANY_LOGIN_ATTEMPTS: Final = "Trop de tentatives de connexion. Réessayez dans quelques minutes."

# --- Password reset -----------------------------------------------------------
PASSWORD_RESET_REQUESTED: Final = (
    "Si un compte correspond à cette adresse, un e-mail de réinitialisation vient d’être envoyé."
)
PASSWORD_RESET_INVALID: Final = (
    "Ce lien de réinitialisation est invalide ou a expiré. Faites une nouvelle demande."
)

# --- Profile ------------------------------------------------------------------
INTEREST_INVALID: Final = "Chaque centre d’intérêt doit contenir entre 1 et 50 caractères."
DISPLAY_NAME_BLANK: Final = "Le nom affiché ne peut pas être vide."

# --- Administration -----------------------------------------------------------
USER_NOT_FOUND: Final = "Utilisateur introuvable."
CANNOT_CHANGE_OWN_ROLE: Final = "Vous ne pouvez pas modifier votre propre rôle."
CANNOT_DEACTIVATE_SELF: Final = "Vous ne pouvez pas désactiver votre propre compte."

# --- E-mail subjects ----------------------------------------------------------
EMAIL_SUBJECT_WELCOME: Final = "Bienvenue sur la plateforme d’apprentissage"
EMAIL_SUBJECT_PASSWORD_RESET: Final = "Réinitialisation de votre mot de passe"

# --- Courses: catalogue and learning ------------------------------------------
COURSE_NOT_FOUND: Final = "Cours introuvable."
MODULE_NOT_FOUND: Final = "Module introuvable."
LESSON_NOT_FOUND: Final = "Leçon introuvable."
NOT_ENROLLED: Final = "Inscrivez-vous à ce cours pour accéder à ses leçons."
COURSE_CLOSED: Final = "Ce cours n’accepte plus de nouvelles inscriptions."
PROGRESS_REQUIRES_ENROLLMENT: Final = (
    "Vous devez être inscrit à ce cours pour enregistrer votre progression."
)
TAG_INVALID: Final = "Chaque mot-clé doit contenir entre 1 et 50 caractères."

# --- Courses: authoring (studio) ----------------------------------------------
NOT_COURSE_OWNER: Final = "Seul l’auteur du cours ou un administrateur peut le modifier."
SLUG_TAKEN: Final = "Cette adresse de cours est déjà utilisée."
SLUG_INVALID: Final = (
    "L’adresse du cours ne peut contenir que des lettres minuscules sans accent, "
    "des chiffres et des tirets."
)
COURSE_EMPTY: Final = "Ajoutez au moins une leçon avant de publier le cours."
TEXT_LESSON_EMPTY: Final = "La leçon « {title} » n’a pas encore de contenu."
INVALID_STATUS_TRANSITION: Final = (
    "Ce changement de statut n’est pas possible depuis l’état actuel du cours."
)
UNPUBLISH_WITH_LEARNERS: Final = (
    "Des apprenants sont inscrits : archivez le cours plutôt que de le repasser en brouillon."
)
STRUCTURE_LOCKED: Final = (
    "Ce cours a déjà été publié : ses modules et leçons ne peuvent plus être supprimés, "
    "afin de préserver l’historique des apprenants. Archivez le cours si nécessaire."
)
COURSE_DELETE_LOCKED: Final = (
    "Ce cours a déjà été publié et ne peut plus être supprimé. Archivez-le plutôt."
)
REORDER_MISMATCH: Final = (
    "La liste doit contenir exactement les éléments actuels, chacun une seule fois."
)
LESSON_MEDIA_MISSING: Final = (
    "Ajoutez le fichier de la leçon « {title} » avant de publier le cours."
)

# --- Activity -------------------------------------------------------------------
WATCH_NOT_A_VIDEO: Final = "Cette leçon n’est pas une vidéo."
HEATMAP_NEEDS_VIDEO: Final = "La carte de visionnage concerne une leçon vidéo de durée connue."
EXPORT_NEEDS_COURSE: Final = "Précisez le cours dont vous voulez exporter l’activité."
WATCH_IMPLAUSIBLE: Final = "Ce rapport de visionnage n’est pas cohérent avec le temps écoulé."
DELETE_ACCOUNT_OWNS_COURSES: Final = (
    "Vous êtes l’auteur de cours : confiez-les à un autre formateur avant de supprimer "
    "votre compte."
)

# --- Quizzes ------------------------------------------------------------------------
NOT_A_QUIZ: Final = "Cette leçon n’est pas un quiz."
QUIZ_EMPTY: Final = "Ajoutez au moins une question au quiz « {title} » avant de publier le cours."
QUIZ_NEEDS_CORRECT: Final = "Chaque question doit avoir au moins une bonne réponse."
QUIZ_SINGLE_NEEDS_ONE: Final = (
    "Une question à choix unique doit avoir exactement une bonne réponse."
)
QUIZ_DUPLICATE_OPTIONS: Final = "Deux réponses d’une même question sont identiques."
OWNER_NOT_INSTRUCTOR: Final = (
    "Le nouveau propriétaire doit être un formateur ou un administrateur actif."
)

# --- Media files ------------------------------------------------------------------
MEDIA_NOT_FOUND: Final = "Fichier introuvable."
LESSON_HAS_NO_MEDIA: Final = "Cette leçon n’a pas encore de fichier."
MEDIA_TEXT_LESSON: Final = "Seules les leçons vidéo et document acceptent un fichier."
MEDIA_VIDEO_ONLY: Final = "Seules les vidéos au format MP4 (.mp4) sont acceptées."
MEDIA_PDF_ONLY: Final = "Seuls les documents au format PDF (.pdf) sont acceptés."
MEDIA_TOO_LARGE: Final = "Fichier trop volumineux : {limit} maximum."
MEDIA_FILENAME_INVALID: Final = "Le nom du fichier n’est pas valide."
MEDIA_NOT_RECEIVED: Final = (
    "Le fichier n’a pas encore été reçu par le stockage. Terminez l’envoi puis réessayez."
)
MEDIA_UPLOAD_EXPIRED: Final = "Le délai d’envoi est dépassé. Relancez l’envoi du fichier."
MEDIA_SIZE_MISMATCH: Final = "Le fichier reçu ne correspond pas au fichier annoncé."
MEDIA_ALREADY_REJECTED: Final = "Ce fichier a été refusé. Relancez l’envoi avec un fichier valide."
MEDIA_REQUIRED: Final = (
    "Ce cours a été publié : la leçon doit garder un fichier. Remplacez-le plutôt "
    "que de le supprimer."
)

# --- Recommendations ---------------------------------------------------------------
RECOMMENDER_NOT_FOUND: Final = "Algorithme de recommandation inconnu."
RECOMMENDER_MODEL_NOT_READY: Final = (
    "Le modèle sémantique doit être prêt avant de choisir cet algorithme pour la plateforme."
)
RECOMMENDER_HISTORY_UNKNOWN: Final = "Un des cours de l’historique n’est pas publié."
