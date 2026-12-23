"""Sentence embeddings: courses and interests as points in a meaning space.

A multilingual Sentence Transformers model turns a text into a vector of
384 numbers such that texts with similar *meanings* are close, even without
a word in common ("apprentissage automatique" and "machine learning").

The model is an optional dependency (PyTorch is large): install it with
``make install-semantic``. It is then *prepared* (downloaded once, loaded
into memory) from the lab, in a background thread, so that no request waits
minutes for it. Until it is ready, the embedding algorithms raise
``ModelUnavailable`` and the service falls back, saying why.

The encoder is a module-level object behind a small interface; tests swap
in a fake encoder with ``use_encoder``.
"""

from __future__ import annotations

import importlib.util
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, Protocol

import numpy as np
from numpy.typing import NDArray

from .base import ModelUnavailable

logger = logging.getLogger(__name__)

ModelState = Literal["not_installed", "not_prepared", "loading", "ready", "error"]

Matrix = NDArray[np.float32]


@dataclass(frozen=True, slots=True)
class ModelStatus:
    state: ModelState
    model: str
    revision: str
    error: str | None = None


class Encoder(Protocol):
    name: str

    def status(self) -> ModelStatus: ...

    def prepare(self) -> ModelStatus: ...

    def encode(self, texts: list[str]) -> Matrix:
        """One L2-normalised row per text."""
        ...


class SentenceTransformerEncoder:
    """The real model, loaded lazily in a background thread."""

    def __init__(self, model: str, revision: str, threads: int) -> None:
        self.name = model
        self.revision = revision
        self.threads = threads
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="semantic-model")
        self._model: Any = None
        self._state: ModelState = "not_prepared"
        self._error: str | None = None

    @staticmethod
    def installed() -> bool:
        return importlib.util.find_spec("sentence_transformers") is not None

    def status(self) -> ModelStatus:
        state: ModelState = self._state if self.installed() else "not_installed"
        return ModelStatus(state, self.name, self.revision, self._error)

    def prepare(self) -> ModelStatus:
        with self._lock:
            if not self.installed():
                raise ModelUnavailable(
                    "Le modèle sémantique n’est pas installé : lancez « make install-semantic » "
                    "puis redémarrez l’API."
                )
            if self._state not in ("loading", "ready"):
                self._state, self._error = "loading", None
                self._pool.submit(self._load)
            return self.status()

    def _load(self) -> None:
        try:
            import torch
            from sentence_transformers import SentenceTransformer

            torch.set_num_threads(self.threads)
            options = {"device": "cpu", "revision": self.revision, "trust_remote_code": False}
            try:  # already downloaded: no network
                model = SentenceTransformer(self.name, local_files_only=True, **options)
            except (OSError, ValueError):
                model = SentenceTransformer(self.name, **options)
            model.eval()
            with self._lock:
                self._model, self._state = model, "ready"
            logger.info("Semantic model %s ready", self.name)
        except Exception as error:  # report, never crash the API
            logger.exception("Semantic model preparation failed")
            with self._lock:
                self._state = "error"
                self._error = (
                    f"Préparation impossible ({type(error).__name__}) : vérifiez "
                    "l’installation, l’accès réseau et l’espace disque, puis réessayez."
                )

    def encode(self, texts: list[str]) -> Matrix:
        with self._lock:
            model = self._model
        if model is None:
            raise ModelUnavailable(
                "Le modèle sémantique n’est pas prêt : préparez-le dans "
                "Administration → Algorithmes."
            )
        vectors = model.encode(
            texts,
            batch_size=16,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


_encoder: Encoder | None = None


def configure(model: str, revision: str, threads: int) -> None:
    """Called once at start-up with the settings."""
    global _encoder
    _encoder = SentenceTransformerEncoder(model, revision, threads)


def use_encoder(encoder: Encoder | None) -> None:
    """Replace the encoder (tests); ``None`` restores an unconfigured state."""
    global _encoder
    _encoder = encoder
    _document_embeddings.cache_clear()


def encoder() -> Encoder:
    if _encoder is None:
        raise ModelUnavailable("Le modèle sémantique n’est pas configuré.")
    return _encoder


def status() -> ModelStatus | None:
    return _encoder.status() if _encoder is not None else None


@lru_cache(maxsize=4)
def _document_embeddings(model: str, documents: tuple[str, ...]) -> Matrix:
    return encoder().encode(list(documents))


NOT_READY = {
    "not_installed": "Le modèle sémantique n’est pas installé (make install-semantic).",
    "not_prepared": "Le modèle sémantique n’est pas prêt : préparez-le dans "
    "Administration → Algorithmes.",
    "loading": "Le modèle sémantique est en cours de préparation.",
    "error": "La préparation du modèle sémantique a échoué : voir Administration → Algorithmes.",
}


def document_embeddings(documents: tuple[str, ...]) -> Matrix:
    """Embeddings of the catalogue, cached per model and catalogue."""
    current = encoder()
    state = current.status().state
    if state != "ready":
        raise ModelUnavailable(NOT_READY[state])
    return _document_embeddings(current.name, documents)
