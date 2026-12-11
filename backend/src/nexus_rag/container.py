"""Wires the application together. The API and the worker share this composition root."""

import uuid
from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from nexus_rag.config import Settings
from nexus_rag.db.session import SessionFactory, create_engine, create_session_factory
from nexus_rag.embeddings.base import Embedder, create_embedder
from nexus_rag.generation.providers import create_provider
from nexus_rag.generation.service import AnswerService
from nexus_rag.ingestion.service import IngestionService
from nexus_rag.ingestion.storage import FileStorage, LocalFileStorage
from nexus_rag.retrieval.pipeline import Retriever
from nexus_rag.retrieval.rerank import Reranker, create_reranker
from nexus_rag.retrieval.store import VectorStore, create_qdrant_client, create_vector_store
from nexus_rag.security.crypto import CredentialCipher
from nexus_rag.security.ratelimit import MemoryRateLimiter, RateLimiter, RedisRateLimiter
from nexus_rag.services.chat import ChatService
from nexus_rag.services.evaluations import EvaluationService
from nexus_rag.services.jobs import CeleryJobQueue, InlineJobQueue, JobQueue
from nexus_rag.services.search import SearchService


@dataclass(slots=True)
class Container:
    settings: Settings
    engine: AsyncEngine
    sessions: SessionFactory
    qdrant: AsyncQdrantClient
    redis: "Redis | None"
    store: VectorStore
    storage: FileStorage
    embedder: Embedder
    reranker: Reranker
    cipher: CredentialCipher
    limiter: RateLimiter
    ingestion: IngestionService
    search: SearchService
    answers: AnswerService
    chat: ChatService
    evaluations: EvaluationService
    jobs: JobQueue

    async def drop_knowledge_base(
        self, knowledge_base_id: uuid.UUID, storage_keys: list[str]
    ) -> None:
        """Remove derived data of a deleted knowledge base."""
        await self.store.drop_collection(knowledge_base_id)
        for key in storage_keys:
            await self.storage.delete(key)

    async def close(self) -> None:
        if isinstance(self.jobs, InlineJobQueue):
            await self.jobs.drain()
        await self.qdrant.close()
        if self.redis is not None:
            await self.redis.aclose()
        await self.engine.dispose()


def build_container(
    settings: Settings,
    *,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    pooled: bool = True,
) -> Container:
    """Build all services. Pass loaded models in to share them between containers."""
    engine = create_engine(settings.database_url, pooled=pooled)
    sessions = create_session_factory(engine)
    qdrant = create_qdrant_client(settings)
    redis = Redis.from_url(settings.redis_url) if settings.redis_url else None
    store = create_vector_store(qdrant, settings)
    storage = LocalFileStorage(settings.data_dir / "files")
    embedder = embedder or create_embedder(settings)
    reranker = reranker or create_reranker(settings)
    ingestion = IngestionService(settings, sessions, storage, store, embedder)
    search = SearchService(sessions, Retriever(store, embedder, reranker), embedder.model_name)
    answers = AnswerService(lambda kind: create_provider(kind, settings))

    handlers: dict[str, object] = {}
    jobs: JobQueue
    if settings.job_backend == "celery":
        from nexus_rag.worker.celery_app import celery_app

        jobs = CeleryJobQueue(celery_app)
    else:
        jobs = InlineJobQueue(handlers)  # type: ignore[arg-type]

    container = Container(
        settings=settings,
        engine=engine,
        sessions=sessions,
        qdrant=qdrant,
        redis=redis,
        store=store,
        storage=storage,
        embedder=embedder,
        reranker=reranker,
        cipher=CredentialCipher.from_settings(settings),
        limiter=RedisRateLimiter(redis) if redis else MemoryRateLimiter(),
        ingestion=ingestion,
        search=search,
        answers=answers,
        chat=ChatService(settings, sessions, search, answers),
        evaluations=EvaluationService(settings, sessions, embedder, reranker),
        jobs=jobs,
    )
    handlers.update(
        ingest=ingestion.ingest,
        purge=ingestion.purge,
        drop_knowledge_base=container.drop_knowledge_base,
        evaluate=container.evaluations.execute,
    )
    return container
