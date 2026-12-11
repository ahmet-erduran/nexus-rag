"""Celery tasks. Each runs the async services in a fresh event loop."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from functools import cache
from typing import Any

import structlog
from celery import Task

from nexus_rag.config import get_settings
from nexus_rag.container import Container, build_container
from nexus_rag.embeddings.base import Embedder, create_embedder
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.rerank import Reranker, create_reranker
from nexus_rag.worker.celery_app import celery_app

log = get_logger(__name__)
MAX_RETRIES = 4


@cache
def _models() -> tuple[Embedder, Reranker]:
    """Models stay loaded for the life of the worker process."""
    settings = get_settings()
    return create_embedder(settings), create_reranker(settings)


def _run(task: Any, action: Callable[[Container], Awaitable[None]]) -> None:
    async def main() -> None:
        embedder, reranker = _models()
        container = build_container(
            get_settings(), embedder=embedder, reranker=reranker, pooled=False
        )
        try:
            await action(container)
        finally:
            await container.close()

    with structlog.contextvars.bound_contextvars(task_id=task.request.id, task=task.name):
        asyncio.run(main())


def _retry(task: Any, exc: Exception) -> None:
    """Retry infrastructure failures with exponential backoff: 5, 10, 20, 40 seconds."""
    log.warning("task_retry", task=task.name, attempt=task.request.retries, error=repr(exc))
    raise task.retry(exc=exc, countdown=5 * 2**task.request.retries, max_retries=MAX_RETRIES)


@celery_app.task(bind=True, name="nexus.ingest")
def ingest(self: Task, document_id: str, version: int) -> None:
    identifier = uuid.UUID(document_id)
    try:
        _run(self, lambda c: c.ingestion.ingest(identifier, version))
    except Exception as exc:
        if self.request.retries >= MAX_RETRIES:
            log.exception("ingestion_gave_up", document_id=document_id)
            reason = "Processing failed repeatedly. Try again or check the server logs"
            _run(self, lambda c: c.ingestion.mark_failed(identifier, version, reason))
            return
        _retry(self, exc)


@celery_app.task(bind=True, name="nexus.purge")
def purge(self: Task, knowledge_base_id: str, document_id: str, storage_key: str) -> None:
    try:
        _run(
            self,
            lambda c: c.ingestion.purge(
                uuid.UUID(knowledge_base_id), uuid.UUID(document_id), storage_key
            ),
        )
    except Exception as exc:
        _retry(self, exc)


@celery_app.task(bind=True, name="nexus.drop_knowledge_base")
def drop_knowledge_base(self: Task, knowledge_base_id: str, storage_keys: list[str]) -> None:
    try:
        _run(self, lambda c: c.drop_knowledge_base(uuid.UUID(knowledge_base_id), storage_keys))
    except Exception as exc:
        _retry(self, exc)


@celery_app.task(bind=True, name="nexus.evaluate")
def evaluate(self: Task, run_id: str) -> None:
    # Not retried: the service records its own failures on the run.
    _run(self, lambda c: c.evaluations.execute(uuid.UUID(run_id)))
