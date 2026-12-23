"""Every algorithm, with what the lab shows about it.

The texts are for learners of recommender systems, in French: what the
method does, its steps, its formula, its limits. ``sources`` lists the files
the lab may display, in reading order; only files named here can be read,
never a path sent by a client.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from . import parameters as p
from .base import Algorithm
from .best_rated import BestRated
from .bm25 import BM25
from .embeddings import Embeddings
from .embeddings_mmr import EmbeddingsMMR
from .hybrid_content_mmr import HybridContentMMR
from .jaccard import Jaccard
from .lsa import LSA
from .newest import Newest
from .popular import Popular
from .random_baseline import RandomBaseline
from .tfidf import Tfidf
from .tfidf_mmr import TfidfMMR
from .trending import Trending

FamilyId = Literal["baselines", "content", "collaborative", "rules", "hybrid"]


@dataclass(frozen=True, slots=True)
class Family:
    id: FamilyId
    name: str
    description: str


FAMILIES: tuple[Family, ...] = (
    Family(
        "baselines",
        "Méthodes de référence",
        "Des méthodes simples, peu ou pas personnalisées : le niveau que toute méthode "
        "plus élaborée doit dépasser, et le repli quand on ne sait rien de l’apprenant.",
    ),
    Family(
        "content",
        "Basées sur le contenu",
        "Comparer ce que l’on sait de l’apprenant (intérêts, cours suivis) au texte des cours.",
    ),
    Family(
        "collaborative",
        "Filtrage collaboratif",
        "Apprendre des choix des autres apprenants. Étape 10.",
    ),
    Family(
        "rules",
        "Règles pédagogiques",
        "Filtrer et ordonner selon le niveau, les prérequis, la progression. Étape 10.",
    ),
    Family("hybrid", "Hybrides", "Combiner plusieurs familles. Étape 10."),
)

_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Spec:
    id: str
    name: str
    family: FamilyId
    summary: str
    steps: tuple[str, ...]
    formula: str
    limitations: tuple[str, ...]
    algorithm: Algorithm
    parameters: Mapping[str, p.Parameter] = field(default_factory=dict)
    sources: tuple[str, ...] = ()
    #: Needs the optional sentence-embedding model.
    semantic: bool = False
    #: Personalised: uses the learner's profile.
    personalised: bool = True
    #: Also in the original project (kept for comparison).
    original: bool = False
    version: str = "1.0"

    def read_sources(self) -> list[tuple[str, str]]:
        return [(f"app/recommenders/{name}", (_ROOT / name).read_text()) for name in self.sources]


_VECTOR_SOURCES = ("vectors.py", "base.py")
_MMR = {"lambda": p.MMR_LAMBDA, "candidate_pool": p.MMR_POOL}

SPECS: tuple[Spec, ...] = (
    # --- Baselines ---------------------------------------------------------------
    Spec(
        "popular",
        "Popularité",
        "baselines",
        "Les cours suivis par le plus grand nombre d’apprenants.",
        (
            "Compter les apprenants inscrits à chaque cours.",
            "Écarter les cours déjà suivis par l’apprenant.",
            "Trier par nombre décroissant, puis par identifiant en cas d’égalité.",
        ),
        "score(i) = nombre d’apprenants distincts inscrits à i",
        (
            "Identique pour tous : aucune personnalisation.",
            "Renforce les cours déjà populaires ; un nouveau cours n’apparaît jamais.",
        ),
        Popular(),
        sources=("popular.py", "base.py"),
        personalised=False,
        original=True,
    ),
    Spec(
        "random",
        "Aléatoire",
        "baselines",
        "Un tirage au hasard : le plancher de toute évaluation.",
        (
            "Mélanger les cours candidats avec un générateur initialisé par l’apprenant "
            "et la graine.",
            "Garder les K premiers.",
        ),
        "P(i dans la liste) = K / nombre de candidats",
        ("Aucune pertinence : sert uniquement de point de comparaison.",),
        RandomBaseline(),
        {"seed": p.integer("Graine", "Changer la graine change le tirage.", 0, 0, 1_000_000)},
        sources=("random_baseline.py",),
        personalised=False,
    ),
    Spec(
        "newest",
        "Nouveautés",
        "baselines",
        "Les cours publiés le plus récemment.",
        ("Trier les cours candidats par date de publication décroissante.",),
        "score(i) = 1 / (1 + jours depuis la publication)",
        ("Non personnalisé ; un cours ancien et excellent n’apparaît jamais.",),
        Newest(),
        sources=("newest.py",),
        personalised=False,
    ),
    Spec(
        "trending",
        "Tendances",
        "baselines",
        "Les cours qui attirent des apprenants en ce moment.",
        (
            "Retenir les inscriptions de la fenêtre récente.",
            "Pondérer chacune par 0,5^(âge / demi-vie) : une inscription d’hier compte "
            "plus qu’une du mois dernier.",
            "Trier par somme décroissante.",
        ),
        "score(i) = Σ_{inscriptions récentes} 0,5^(âge / demi-vie)",
        (
            "Non personnalisé.",
            "Sensible aux effets de mode et aux inscriptions groupées d’une même classe.",
        ),
        Trending(),
        {
            "window_days": p.integer(
                "Fenêtre (jours)", "Seules les inscriptions de cette période comptent.", 30, 1, 365
            ),
            "half_life_days": p.number(
                "Demi-vie (jours)",
                "Âge auquel une inscription ne compte plus que pour moitié.",
                7.0,
                0.5,
                180.0,
            ),
        },
        sources=("trending.py",),
        personalised=False,
    ),
    Spec(
        "best_rated",
        "Mieux notés",
        "baselines",
        "Les cours dont les leçons sont jugées utiles, avec une moyenne bayésienne.",
        (
            "Compter les réponses « utile » et « pas utile » aux leçons de chaque cours.",
            "Calculer la proportion globale r d’avis utiles.",
            "Rapprocher le taux de chaque cours de r, d’autant plus qu’il a peu d’avis.",
        ),
        "score(i) = (u_i + m·r) / (u_i + n_i + m)",
        (
            "Non personnalisé.",
            "Les apprenants qui répondent ne sont pas forcément représentatifs.",
        ),
        BestRated(),
        {
            "prior_weight": p.number(
                "Poids a priori m",
                "Nombre d’avis imaginaires au taux global ajoutés à chaque cours.",
                5.0,
                0.0,
                100.0,
            )
        },
        sources=("best_rated.py",),
        personalised=False,
    ),
    Spec(
        "jaccard",
        "Mots en commun (Jaccard)",
        "baselines",
        "La part de mots partagés entre le profil et le cours, sans pondération.",
        (
            "Former l’ensemble des mots du profil (intérêts, titres et mots-clés des cours "
            "suivis) et celui de chaque cours.",
            "Diviser le nombre de mots communs par le nombre de mots distincts.",
        ),
        "J(A, B) = |A ∩ B| / |A ∪ B|",
        (
            "Tous les mots pèsent autant ; une description longue dilue le score.",
            "Ni synonymes ni variantes : « réseau » et « réseaux » diffèrent.",
        ),
        Jaccard(),
        {"profile_source": p.PROFILE_SOURCE},
        sources=("jaccard.py", "text.py"),
        original=True,
    ),
    # --- Content-based ---------------------------------------------------------------
    Spec(
        "tfidf",
        "TF-IDF + cosinus",
        "content",
        "La référence lexicale : les mots distinctifs pèsent plus que les mots courants.",
        (
            "Construire un texte par cours : titre (deux fois), thème, mots-clés, résumé, "
            "description, titres des modules et des leçons.",
            "Apprendre TF-IDF sur le catalogue : mots et paires de mots, 1 + log(tf), "
            "normalisation L2.",
            "Former le vecteur du profil : somme des intérêts et des cours suivis pondérés.",
            "Trier par similarité cosinus, puis par identifiant.",
        ),
        "score(u, i) = cos(TF-IDF(i), Σ v(intérêt) + Σ w_h · TF-IDF(h))",
        (
            "Aucun synonyme : « IA » et « intelligence artificielle » n’ont rien en commun.",
            "Profil vide ou sans mot du catalogue : repli sur la popularité.",
        ),
        Tfidf(),
        {"profile_source": p.PROFILE_SOURCE},
        sources=("tfidf.py", "lexical.py", *_VECTOR_SOURCES, "text.py"),
        original=True,
    ),
    Spec(
        "tfidf_mmr",
        "TF-IDF + MMR",
        "content",
        "La pertinence TF-IDF, diversifiée pour éviter les doublons.",
        (
            "Calculer la pertinence TF-IDF.",
            "Retenir les meilleurs candidats.",
            "Choisir un à un le cours qui équilibre pertinence et différence avec les cours "
            "déjà choisis.",
        ),
        "MMR(i) = λ · pertinence(i) − (1 − λ) · max_{j choisi} cos(i, j)",
        (
            "Un réordonnancement : la pertinence reste celle de TF-IDF.",
            "Plus de diversité peut signifier un peu moins de pertinence.",
        ),
        TfidfMMR(),
        {"profile_source": p.PROFILE_SOURCE, **_MMR},
        sources=("tfidf_mmr.py", "mmr.py", "tfidf.py", *_VECTOR_SOURCES),
        original=True,
    ),
    Spec(
        "bm25",
        "BM25",
        "content",
        "La fonction de classement des moteurs de recherche : saturation des répétitions "
        "et normalisation par la longueur.",
        (
            "Compter les mots de chaque cours.",
            "Chaque intérêt est une requête ; chaque cours suivi en fournit une (titre, thème, "
            "mots-clés).",
            "Additionner les scores BM25 des requêtes, pondérés comme pour TF-IDF.",
            "Diviser par le meilleur score : le premier cours vaut 1.",
        ),
        "BM25(q, d) = Σ idf(t) · tf·(k1+1) / (tf + k1·(1 − b + b·|d|/moy))",
        (
            "Comme TF-IDF, ignore les synonymes.",
            "Les scores ne sont comparables qu’au sein d’une même liste.",
        ),
        BM25(),
        {
            "profile_source": p.PROFILE_SOURCE,
            "k1": p.number(
                "k1 (saturation)",
                "Plus k1 est grand, plus les répétitions d’un mot continuent de compter.",
                1.2,
                0.0,
                3.0,
            ),
            "b": p.number(
                "b (longueur)",
                "1 pénalise pleinement les cours longs ; 0 ignore la longueur.",
                0.75,
                0.0,
                1.0,
            ),
        },
        sources=("bm25.py", *_VECTOR_SOURCES, "text.py"),
    ),
    Spec(
        "lsa",
        "LSA (thèmes latents)",
        "content",
        "Des thèmes appris du catalogue par décomposition de la matrice TF-IDF : des mots "
        "voisins se rejoignent sans modèle téléchargé.",
        (
            "Calculer la matrice TF-IDF cours × mots.",
            "La factoriser par SVD tronquée en k dimensions latentes.",
            "Projeter le profil dans le même espace.",
            "Trier par cosinus.",
        ),
        "X ≈ U_k Σ_k V_kᵀ ; score(u, i) = cos(U_k Σ_k [i], projection(profil))",
        (
            "Les thèmes ne valent que ce que vaut le catalogue : grossiers s’il est petit.",
            "Les dimensions n’ont pas de nom lisible.",
        ),
        LSA(),
        {
            "profile_source": p.PROFILE_SOURCE,
            "components": p.integer(
                "Dimensions k",
                "Nombre de thèmes latents (au plus le nombre de cours moins un).",
                50,
                2,
                300,
            ),
        },
        sources=("lsa.py", "lexical.py", *_VECTOR_SOURCES),
    ),
    Spec(
        "embeddings",
        "Embeddings de phrases + cosinus",
        "content",
        "Rapprocher les cours par le sens, même sans mot commun.",
        (
            "Préparer le modèle multilingue Sentence Transformers sur le serveur.",
            "Encoder le texte de chaque cours (mis en cache).",
            "Encoder chaque intérêt ; ajouter les cours suivis pondérés.",
            "Trier par cosinus entre vecteurs normalisés.",
        ),
        "score(u, i) = cos(e(i), Σ e(intérêt) + Σ w_h · e(h))",
        (
            "Modèle à installer et à préparer ; plus lent que TF-IDF.",
            "Le modèle ne lit que les premières centaines de mots de chaque cours.",
        ),
        Embeddings(),
        {"profile_source": p.PROFILE_SOURCE},
        sources=("embeddings.py", "semantic.py", *_VECTOR_SOURCES),
        semantic=True,
        original=True,
    ),
    Spec(
        "embeddings_mmr",
        "Embeddings + MMR",
        "content",
        "Proximité de sens et diversité.",
        (
            "Calculer la pertinence sémantique.",
            "Appliquer MMR avec la similarité sémantique entre cours.",
        ),
        "MMR(i) = λ · cos(e(i), profil) − (1 − λ) · max_{j choisi} cos(e(i), e(j))",
        (
            "Mêmes limites que les embeddings.",
            "Une diversité de sens n’est pas une progression pédagogique.",
        ),
        EmbeddingsMMR(),
        {"profile_source": p.PROFILE_SOURCE, **_MMR},
        sources=("embeddings_mmr.py", "mmr.py", "embeddings.py", *_VECTOR_SOURCES),
        semantic=True,
        original=True,
    ),
    Spec(
        "hybrid_content_mmr",
        "TF-IDF + embeddings + MMR",
        "content",
        "Mots exacts et sens combinés, puis diversifiés.",
        (
            "Calculer les pertinences lexicale et sémantique.",
            "Les mélanger avec le poids α, ainsi que les similarités entre cours.",
            "Appliquer MMR.",
        ),
        "pertinence = α · TF-IDF + (1 − α) · embeddings ; puis MMR",
        (
            "Reste basé sur le contenu : aucun signal des autres apprenants.",
            "Les cosinus des deux espaces n’ont pas la même échelle ; α se règle par évaluation.",
        ),
        HybridContentMMR(),
        {
            "profile_source": p.PROFILE_SOURCE,
            **_MMR,
            "alpha": p.number(
                "α (part lexicale)", "1 : TF-IDF seul ; 0 : embeddings seuls.", 0.5, 0.0, 1.0
            ),
        },
        sources=("hybrid_content_mmr.py", "tfidf.py", "embeddings.py", "mmr.py", "vectors.py"),
        semantic=True,
        original=True,
    ),
)

REGISTRY: dict[str, Spec] = {spec.id: spec for spec in SPECS}

#: Used when nothing is configured, and for "similar courses".
DEFAULT_ALGORITHM = "tfidf"
FALLBACK_ALGORITHM = "popular"
