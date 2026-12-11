"""Rerankers score each (query, passage) pair jointly and return values in [0, 1]."""

import asyncio
import threading
from typing import Any, Protocol

from nexus_rag.config import Settings
from nexus_rag.embeddings.cache import load_cached_first
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.text import analyze

log = get_logger(__name__)


class Reranker(Protocol):
    @property
    def model_name(self) -> str: ...

    async def score(self, query: str, passages: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._settings.reranker_model

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                import torch
                from sentence_transformers import CrossEncoder

                torch.set_num_threads(self._settings.model_threads)
                log.info("loading_reranker", model=self.model_name)
                self._model = load_cached_first(
                    lambda local: CrossEncoder(
                        self.model_name,
                        device=self._settings.model_device,
                        max_length=512,
                        # A fixed activation gives every model the same [0, 1] output range.
                        activation_fn=torch.nn.Sigmoid(),
                        local_files_only=local,
                    ),
                    self.model_name,
                )
            return self._model

    def _score(self, query: str, passages: list[str]) -> list[float]:
        scores = self._load().predict(
            [(query, passage) for passage in passages],
            batch_size=self._settings.reranker_batch_size,
            show_progress_bar=False,
        )
        return [float(score) for score in scores]

    async def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        return await asyncio.to_thread(self._score, query, passages)


class OverlapReranker:
    """Fraction of query terms present in the passage. A test double, not a model."""

    model_name = "term-overlap"

    async def score(self, query: str, passages: list[str]) -> list[float]:
        return [term_coverage(query, passage) for passage in passages]


def term_coverage(query: str, passage: str) -> float:
    terms = set(analyze(query))
    return len(terms & set(analyze(passage))) / len(terms) if terms else 0.0


def create_reranker(settings: Settings) -> Reranker:
    if settings.reranker_backend == "overlap":
        return OverlapReranker()
    return CrossEncoderReranker(settings)
