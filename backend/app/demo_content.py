"""French demonstration catalogue.

Fifteen courses across several topics and levels. Fourteen are published
and one stays a draft, to show visibility rules.

The catalogue is built to give the recommenders telling contrasts:

* shared tags across topics (python in programming, data and AI courses);
* synonyms without common words ("intelligence artificielle", "IA",
  "apprentissage automatique"): lexical methods miss them, embeddings and,
  to a degree, LSA do not;
* a homonym trap: "réseaux de neurones" and "réseaux informatiques" share
  their most visible word and nothing else;
* every level, so the rule-based methods of step 10 have something to do.

Lessons are text lessons; videos and PDFs are added from the studio.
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
        title="Intelligence artificielle : panorama",
        summary="Ce que recouvre l’IA aujourd’hui, ses grandes familles de méthodes et ses limites.",
        description="Un tour d’horizon sans code, pour situer les notions avant d’aller plus loin.",
        topic="Intelligence artificielle",
        level=LearnerLevel.BEGINNER,
        tags=("ia", "culture numérique", "éthique"),
        modules=(
            M(
                "Comprendre l’IA",
                (
                    L(
                        "Une brève histoire de l’IA",
                        "Des systèmes experts des années 1980 aux modèles de langage actuels.",
                        15,
                    ),
                    L(
                        "Apprendre à partir d’exemples",
                        "Plutôt que d’écrire des règles, on ajuste un modèle sur des exemples "
                        "annotés : c’est l’idée de l’apprentissage supervisé.",
                        15,
                    ),
                ),
            ),
            M(
                "Enjeux",
                (
                    L(
                        "Biais et équité",
                        "Un modèle reproduit les biais de ses données d’entraînement.",
                        15,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Réseaux de neurones et apprentissage profond",
        summary="Perceptron, rétropropagation et réseaux convolutifs, avec PyTorch.",
        description="Pour qui connaît déjà Python et les bases de l’apprentissage automatique.",
        topic="Intelligence artificielle",
        level=LearnerLevel.ADVANCED,
        tags=("deep learning", "neurones", "python"),
        modules=(
            M(
                "Fondations",
                (
                    L(
                        "Du perceptron au réseau multicouche",
                        "Chaque neurone calcule une somme pondérée suivie d’une activation.",
                        20,
                    ),
                    L(
                        "Rétropropagation du gradient",
                        "Les poids sont corrigés couche par couche pour réduire l’erreur.",
                        25,
                    ),
                ),
            ),
            M(
                "Architectures",
                (
                    L(
                        "Réseaux convolutifs pour les images",
                        "Des filtres partagés détectent bords, textures puis objets.",
                        25,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Visualiser des données avec matplotlib",
        summary="Courbes, histogrammes et nuages de points lisibles et honnêtes.",
        topic="Science des données",
        level=LearnerLevel.INTERMEDIATE,
        tags=("python", "visualisation", "graphiques"),
        modules=(
            M(
                "Tracer",
                (
                    L("Premier graphique", "`plt.plot(x, y)` puis `plt.show()`.", 10),
                    L(
                        "Choisir le bon graphique",
                        "Une évolution se lit sur une courbe ; une distribution, sur un histogramme.",
                        15,
                    ),
                ),
            ),
            M(
                "Soigner",
                (
                    L(
                        "Axes, légendes et couleurs",
                        "Un titre explicite, des axes nommés avec leurs unités.",
                        15,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="SQL : interroger une base de données",
        summary="Sélectionner, filtrer, joindre et agréger des tables avec SQL.",
        topic="Bases de données",
        level=LearnerLevel.BEGINNER,
        tags=("sql", "bases de données", "requêtes"),
        modules=(
            M(
                "Lire des données",
                (
                    L("SELECT et WHERE", "`SELECT nom FROM cours WHERE niveau = 'débutant';`", 15),
                    L(
                        "Trier et limiter",
                        "`ORDER BY` trie ; `LIMIT` restreint le nombre de lignes.",
                        10,
                    ),
                ),
            ),
            M(
                "Combiner",
                (
                    L("Jointures", "`JOIN` associe les lignes de deux tables par une clé.", 20),
                    L("Agrégations", "`GROUP BY` avec `COUNT`, `SUM` ou `AVG`.", 20),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Réseaux informatiques : TCP/IP",
        summary="Adresses IP, routage, TCP et UDP : comment les données traversent Internet.",
        topic="Réseaux",
        level=LearnerLevel.BEGINNER,
        tags=("réseau", "tcp/ip", "internet"),
        modules=(
            M(
                "Adresser",
                (
                    L(
                        "Adresses IPv4 et IPv6",
                        "Une adresse identifie une interface sur un réseau.",
                        15,
                    ),
                    L(
                        "Le routage",
                        "Chaque routeur choisit le saut suivant vers la destination.",
                        20,
                    ),
                ),
            ),
            M(
                "Transporter",
                (
                    L(
                        "TCP et UDP",
                        "TCP garantit l’ordre et la livraison ; UDP privilégie la rapidité.",
                        15,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Sécurité des applications web",
        summary="Les failles les plus fréquentes du web et comment s’en protéger.",
        topic="Sécurité",
        level=LearnerLevel.INTERMEDIATE,
        tags=("sécurité", "web", "owasp"),
        modules=(
            M(
                "Attaques courantes",
                (
                    L("Injection SQL", "Ne jamais concaténer une saisie dans une requête.", 20),
                    L(
                        "Cross-site scripting",
                        "Échapper tout contenu affiché qui vient d’un utilisateur.",
                        20,
                    ),
                ),
            ),
            M(
                "Défenses",
                (
                    L(
                        "Sessions et CSRF",
                        "Cookies HttpOnly, SameSite et jeton anti-CSRF.",
                        20,
                    ),
                ),
            ),
        ),
    ),
    DemoCourse(
        title="Linux en ligne de commande",
        summary="Naviguer, manipuler des fichiers et automatiser avec le shell Bash.",
        topic="Systèmes",
        level=LearnerLevel.BEGINNER,
        tags=("linux", "shell", "bash"),
        modules=(
            M(
                "Le terminal",
                (
                    L("Se déplacer", "`pwd`, `ls`, `cd` : où suis-je, qu’y a-t-il ici ?", 10),
                    L("Fichiers et droits", "`chmod` règle qui peut lire, écrire, exécuter.", 15),
                ),
            ),
            M(
                "Automatiser",
                (L("Premiers scripts Bash", "Un script enchaîne des commandes.", 20),),
            ),
        ),
    ),
    DemoCourse(
        title="Créer une interface web avec React",
        summary="Composants, état et appels d’API : une application web moderne en JavaScript.",
        topic="Développement web",
        level=LearnerLevel.INTERMEDIATE,
        tags=("javascript", "react", "web"),
        modules=(
            M(
                "Composants",
                (
                    L("JSX", "Un composant est une fonction qui renvoie du balisage.", 15),
                    L(
                        "État et événements",
                        "`useState` conserve une valeur entre deux rendus.",
                        20,
                    ),
                ),
            ),
            M(
                "Données",
                (L("Appeler une API", "Charger des données avec `fetch` et les afficher.", 20),),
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
