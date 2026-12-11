"""Embedding interface and implementations."""

import asyncio
import hashlib
import math
import threading
from typing import Any, Protocol

from nexus_rag.config import Settings
from nexus_rag.embeddings.cache import load_cached_first
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.text import analyze

log = get_logger(__name__)


class Embedder(Protocol):
    @property
    def model_name(self) -> str: ...

    @property
    def min_similarity(self) -> float:
        """Best-passage similarity below which a question is off topic for this model."""
        ...

    async def dimension(self) -> int: ...

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """Local embeddings. The model loads on first use and then stays in memory."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._settings.embedding_model

    @property
    def min_similarity(self) -> float:
        return self._settings.embedding_min_similarity

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                import torch
                from sentence_transformers import SentenceTransformer

                torch.set_num_threads(self._settings.model_threads)
                log.info("loading_embedding_model", model=self.model_name)
                self._model = load_cached_first(
                    lambda local: SentenceTransformer(
                        self.model_name,
                        device=self._settings.model_device,
                        local_files_only=local,
                    ),
                    self.model_name,
                )
            return self._model

    def _encode(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        vectors = model.encode(
            texts,
            batch_size=self._settings.embedding_batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in vector] for vector in vectors]

    async def dimension(self) -> int:
        model = await asyncio.to_thread(self._load)
        return int(model.get_embedding_dimension())

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        prefix = self._settings.embedding_document_prefix
        return await asyncio.to_thread(self._encode, [prefix + text for text in texts])

    async def embed_query(self, text: str) -> list[float]:
        prefix = self._settings.embedding_query_prefix
        return (await asyncio.to_thread(self._encode, [prefix + text]))[0]


class HashingEmbedder:
    """Deterministic bag-of-words vectors by feature hashing.

    It captures shared vocabulary, not meaning. It exists so that tests and smoke runs
    exercise the real pipeline without downloading a model.
    """

    model_name = "hashing-384"
    min_similarity = 0.1
    _size = 384

    async def dimension(self) -> int:
        return self._size

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._size
        for term in analyze(text):
            digest = hashlib.blake2b(term.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self._size
            vector[index] += 1.0 if digest[4] & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0:
            # Cosine similarity is undefined for a zero vector.
            vector[0], norm = 1.0, 1.0
        return [x / norm for x in vector]


def create_embedder(settings: Settings) -> Embedder:
    if settings.embedding_backend == "hashing":
        return HashingEmbedder()
    return SentenceTransformerEmbedder(settings)
