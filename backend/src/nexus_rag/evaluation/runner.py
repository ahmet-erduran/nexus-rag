"""Orchestrates an evaluation and records what is needed to reproduce it."""

import platform
import uuid
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from nexus_rag import __version__
from nexus_rag.config import Settings
from nexus_rag.embeddings.base import Embedder
from nexus_rag.evaluation.answer_eval import evaluate_answers
from nexus_rag.evaluation.dataset import EvalDataset
from nexus_rag.evaluation.retrieval_eval import STRATEGIES, evaluate_strategies, index_corpus
from nexus_rag.generation.service import AnswerService
from nexus_rag.generation.types import ModelSpec
from nexus_rag.ingestion.chunking import ChunkingConfig
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.pipeline import RetrievalConfig, Retriever
from nexus_rag.retrieval.rerank import Reranker
from nexus_rag.retrieval.store import VectorStore

log = get_logger(__name__)


def environment(settings: Settings, embedder: Embedder, reranker: Reranker) -> dict[str, Any]:
    packages = {}
    for name in ("sentence-transformers", "transformers", "torch", "qdrant-client"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = "not installed"
    return {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "nexus_rag": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "device": settings.model_device,
        "qdrant": "embedded" if not settings.qdrant_url.startswith("http") else "server",
        "embedding_model": embedder.model_name,
        "reranker_model": reranker.model_name,
        "packages": packages,
    }


async def run_evaluation(
    dataset: EvalDataset,
    settings: Settings,
    store: VectorStore,
    embedder: Embedder,
    reranker: Reranker,
    *,
    strategies: list[str] | None = None,
    chunking: ChunkingConfig | None = None,
    retrieval: dict[str, Any] | None = None,
    answers: AnswerService | None = None,
    answer_spec: ModelSpec | None = None,
    judge_spec: ModelSpec | None = None,
    collection_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Index the dataset, evaluate, and clean up. Returns a JSON-serializable report."""
    chunking = chunking or ChunkingConfig()
    retrieval = retrieval or {}
    retriever = Retriever(store, embedder, reranker)
    collection_id = collection_id or uuid.uuid4()
    try:
        corpus = await index_corpus(dataset, chunking, settings, store, embedder, collection_id)
        answerable = [q for q in dataset.questions if q.answerable]
        report: dict[str, Any] = {
            "environment": environment(settings, embedder, reranker),
            "dataset": {
                "fingerprint": dataset.fingerprint,
                "documents": len(dataset.documents),
                "questions": len(dataset.questions),
                "answerable": len(answerable),
                "chunks": len(corpus.records),
                "index_seconds": corpus.build_seconds,
                # Quotes cut in two by a chunk boundary cannot be retrieved by any strategy.
                "questions_without_whole_evidence": [
                    q.id for q in answerable if corpus.relevant_total(q) == 0
                ],
            },
            "chunking": chunking.model_dump(mode="json"),
            "strategies": await evaluate_strategies(
                dataset, corpus, retriever, strategies or list(STRATEGIES), retrieval
            ),
        }
        if answers is not None and answer_spec is not None:
            report["answers"] = await evaluate_answers(
                dataset,
                corpus,
                retriever,
                answers,
                embedder,
                RetrievalConfig.model_validate(retrieval),
                answer_spec,
                judge=judge_spec,
                judge_timeout_settings=settings,
            )
        return report
    finally:
        try:
            await store.drop_collection(collection_id)
        except Exception:
            # Must neither discard a finished report nor hide the error that ended the run.
            log.exception(
                "evaluation_cleanup_failed", collection=store.collection_name(collection_id)
            )
