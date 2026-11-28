"""French demonstration catalogue.

Seven courses across several topics and levels: enough to explore the
catalogue, search and enrolment now, and to give the recommenders
meaningful contrasts later (shared tags, overlapping topics, different
levels). Six are published and one stays a draft, to show visibility rules.

Lessons are text lessons for now. Videos and PDFs arrive with MinIO in step 4.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models.user import LearnerLevel


@dataclass(frozen=True)
class DemoLesson:
    title: str
    body: str
    minutes: int


@dataclass(frozen=True)
class DemoModule:
    title: str
    lessons: tuple[DemoLesson, ...]
    description: str = ""


@dataclass(frozen=True)
class DemoCourse:
    title: str
    summary: str
    topic: str
    level: LearnerLevel
    tags: tuple[str, ...]
    modules: tuple[DemoModule, ...]
    description: str = ""
    publish: bool = True
    extra: dict[str, str] = field(default_factory=dict)


L = DemoLesson
M = DemoModule

COURSES: tuple[DemoCourse, ...] = (
    DemoCourse(
        title="Les bases de Python",
        summary="Variables, conditions, boucles et fonctions : écrire ses premiers programmes.",
        description="Un premier contact progressif avec Python, sans prérequis.",
        topic="Programmation",
        level=LearnerLevel.BEGINNER,
        tags=("python", "programmation", "algorithmique"),
        modules=(
            M(
                "Premiers pas",
                (
                    L(
                        "Installer Python et lancer un programme",
                        '## Objectif\n\nInstaller l’interpréteur et exécuter `print("Bonjour")`.\n\n'
                        "Python se lance depuis un terminal avec la commande `python`.",
                        10,
                    ),
                    L(
                        "Variables et types",
                        "Une **variable** associe un nom à une valeur : `age = 30`.\n\n"
                        "Les types de base sont `int`, `float`, `str` et `bool`.",
                        15,
                    ),
                ),
            ),
            M(
                "Contrôler l’exécution",
                (
                    L(
                        "Conditions",
                        "L’instruction `if` exécute un bloc seulement si une condition est vraie.",
                        15,
                    ),
                    L(
                        "Boucles",
                        "`for` parcourt une séquence ; `while` répète tant qu’une condition est vraie.",
                        20,
                    ),
                    L(
                        "Fonctions",
                        "Une fonction regroupe des instructions réutilisables : `def saluer(nom): ...`",
                        20,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Analyse de données avec pandas",
        summary="Charger, nettoyer, filtrer et résumer des tableaux de données en Python.",
        topic="Science des données",
        level=LearnerLevel.INTERMEDIATE,
        tags=("python", "pandas", "données"),
        modules=(
            M(
                "Manipuler des tableaux",
                (
                    L(
                        "Séries et DataFrames",
                        "Un `DataFrame` est un tableau à colonnes nommées ; chaque colonne est une `Series`.",
                        20,
                    ),
                    L(
                        "Lire un fichier CSV",
                        '`pd.read_csv("ventes.csv")` charge un fichier ; vérifiez les types avec `dtypes`.',
                        15,
                    ),
                ),
            ),
            M(
                "Préparer et résumer",
                (
                    L(
                        "Valeurs manquantes",
                        "Repérez-les avec `isna()`, puis supprimez-les ou remplacez-les selon le contexte.",
                        20,
                    ),
                    L(
                        "Regrouper et agréger",
                        "`groupby` suivi de `mean` ou `sum` résume les données par catégorie.",
                        25,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Introduction aux systèmes de recommandation",
        summary="Comprendre comment une plateforme propose le bon contenu à la bonne personne.",
        description="Du filtrage par contenu au filtrage collaboratif, avec les métriques d’évaluation.",
        topic="Intelligence artificielle",
        level=LearnerLevel.INTERMEDIATE,
        tags=("recommandation", "filtrage collaboratif", "apprentissage automatique"),
        modules=(
            M(
                "Les grandes familles",
                (
                    L(
                        "Recommandation par le contenu",
                        "On compare le profil d’un utilisateur aux descriptions des ressources, "
                        "par exemple avec une représentation TF-IDF.",
                        20,
                    ),
                    L(
                        "Filtrage collaboratif",
                        "On s’appuie sur les comportements d’utilisateurs semblables : "
                        "« ceux qui ont aimé ceci ont aussi aimé cela ».",
                        20,
                    ),
                    L(
                        "Approches hybrides",
                        "Combiner plusieurs signaux atténue le problème du démarrage à froid.",
                        15,
                    ),
                ),
            ),
            M(
                "Évaluer une recommandation",
                (
                    L(
                        "Précision et rappel à K",
                        "Parmi les K premiers éléments proposés, combien sont pertinents ?",
                        20,
                    ),
                    L(
                        "Diversité et couverture",
                        "Une bonne liste n’est pas seulement précise : elle évite la redondance.",
                        15,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Statistiques descriptives pour débutants",
        summary="Moyenne, médiane, dispersion et graphiques : décrire un jeu de données.",
        topic="Mathématiques",
        level=LearnerLevel.BEGINNER,
        tags=("statistiques", "probabilités", "données"),
        modules=(
            M(
                "Résumer une série",
                (
                    L(
                        "Moyenne et médiane",
                        "La médiane résiste mieux que la moyenne aux valeurs extrêmes.",
                        15,
                    ),
                    L(
                        "Écart-type",
                        "L’écart-type mesure la dispersion des valeurs autour de la moyenne.",
                        20,
                    ),
                ),
            ),
            M(
                "Visualiser",
                (
                    L(
                        "Histogrammes et boîtes à moustaches",
                        "Un histogramme montre la forme d’une distribution ; une boîte à moustaches "
                        "met en évidence les valeurs atypiques.",
                        20,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Créer une API web avec FastAPI",
        summary="Routes, validation, base de données et tests pour une API moderne en Python.",
        topic="Développement web",
        level=LearnerLevel.INTERMEDIATE,
        tags=("python", "api", "web"),
        modules=(
            M(
                "Les fondations",
                (
                    L(
                        "Première route",
                        'Un décorateur `@app.get("/")` associe une fonction à une adresse.',
                        15,
                    ),
                    L(
                        "Validation avec Pydantic",
                        "Les annotations de type décrivent les données attendues ; "
                        "les erreurs sont renvoyées automatiquement.",
                        20,
                    ),
                ),
            ),
            M(
                "Aller plus loin",
                (
                    L(
                        "Injection de dépendances",
                        "`Depends` fournit à chaque route ce dont elle a besoin : session, utilisateur…",
                        20,
                    ),
                    L(
                        "Tester son API",
                        "Un client HTTP de test envoie des requêtes sans démarrer de serveur.",
                        20,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Apprentissage automatique : premiers modèles",
        summary="Régression, classification et validation croisée avec scikit-learn.",
        topic="Intelligence artificielle",
        level=LearnerLevel.ADVANCED,
        tags=("apprentissage automatique", "scikit-learn", "modèles"),
        modules=(
            M(
                "Apprendre à partir d’exemples",
                (
                    L(
                        "Régression linéaire",
                        "Le modèle ajuste une droite qui minimise l’erreur quadratique moyenne.",
                        25,
                    ),
                    L(
                        "Classification",
                        "Une régression logistique estime la probabilité d’appartenir à une classe.",
                        25,
                    ),
                ),
            ),
            M(
                "Évaluer un modèle",
                (
                    L(
                        "Jeux d’entraînement et de test",
                        "On évalue toujours un modèle sur des données qu’il n’a pas vues.",
                        15,
                    ),
                    L(
                        "Validation croisée",
                        "La validation croisée répète l’évaluation sur plusieurs découpages.",
                        20,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Gestion de projet agile",
        summary="Organiser le travail en itérations courtes avec Scrum et Kanban.",
        topic="Gestion de projet",
        level=LearnerLevel.BEGINNER,
        tags=("agile", "scrum", "organisation"),
        publish=False,  # stays a draft: invisible in the catalogue
        modules=(
            M(
                "Principes",
                (
                    L(
                        "Le manifeste agile",
                        "Quatre valeurs privilégient les individus, le logiciel opérationnel, "
                        "la collaboration et l’adaptation au changement.",
                        15,
                    ),
                ),
            ),
        ),
    ),
)
