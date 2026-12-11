"""Evaluation runs started from the web application."""

import asyncio
import uuid
from typing import Any

from sqlalchemy import update

from nexus_rag.config import Settings
from nexus_rag.db.base import utcnow
from nexus_rag.db.models import EvaluationRun, RunStatus
from nexus_rag.db.session import SessionFactory
from nexus_rag.embeddings.base import Embedder
from nexus_rag.evaluation.dataset import load_dataset
from nexus_rag.evaluation.runner import run_evaluation
from nexus_rag.ingestion.chunking import ChunkingConfig
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.rerank import Reranker
from nexus_rag.retrieval.store import create_qdrant_client, create_vector_store

log = get_logger(__name__)


class EvaluationService:
    """Runs use the bundled synthetic dataset in a temporary collection, never user data."""

    def __init__(
        self,
        settings: Settings,
        sessions: SessionFactory,
        embedder: Embedder,
        reranker: Reranker,
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._embedder = embedder
        self._reranker = reranker

    async def execute(self, run_id: uuid.UUID) -> None:
        async with self._sessions.begin() as session:
            run = await session.get(EvaluationRun, run_id)
            if run is None or run.status != RunStatus.PENDING:
                return
            run.status = RunStatus.RUNNING
            config = dict(run.config)
        try:
            results = await self._evaluate(config)
        except Exception:
            log.exception("evaluation_failed", run_id=str(run_id))
            await self._finish(
                run_id, RunStatus.FAILED, error="The evaluation failed. See the worker log"
            )
            return
        await self._finish(run_id, RunStatus.COMPLETED, results=results)

    async def _evaluate(self, config: dict[str, Any]) -> dict[str, Any]:
        dataset = await asyncio.to_thread(load_dataset, self._settings.eval_dataset_dir)
        settings = self._settings.model_copy(update={"qdrant_url": ":memory:"})
        client = create_qdrant_client(settings)
        try:
            return await run_evaluation(
                dataset,
                settings,
                create_vector_store(client, settings, evaluation=True),
                self._embedder,
                self._reranker,
                strategies=config["strategies"],
                chunking=ChunkingConfig.model_validate(config["chunking"]),
                retrieval=config["retrieval"],
            )
        finally:
            await client.close()

    async def _finish(
        self,
        run_id: uuid.UUID,
        status: RunStatus,
        *,
        results: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        async with self._sessions.begin() as session:
            await session.execute(
                update(EvaluationRun)
                .where(EvaluationRun.id == run_id)
                .values(status=status, results=results, error=error, finished_at=utcnow())
            )
