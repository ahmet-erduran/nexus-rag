"""Behaviour that only exists with real PostgreSQL, Qdrant and Redis."""

import asyncio
import uuid

import pytest
from celery.contrib.testing.worker import start_worker
from qdrant_client import AsyncQdrantClient
from redis.asyncio import Redis

from nexus_rag.config import Settings
from nexus_rag.container import Container
from nexus_rag.db.models import Document, KnowledgeBase, User
from nexus_rag.errors import SearchUnavailableError
from nexus_rag.retrieval.store import AccessScope, VectorStore
from nexus_rag.security.ratelimit import RedisRateLimiter
from nexus_rag.services.jobs import CeleryJobQueue
from tests.conftest import REDIS_URL

pytestmark = pytest.mark.services


async def test_redis_rate_limit_is_shared_and_atomic() -> None:
    assert REDIS_URL
    redis = Redis.from_url(REDIS_URL)
    key = uuid.uuid4().hex
    limiters = [RedisRateLimiter(redis), RedisRateLimiter(redis)]
    results = await asyncio.gather(*(limiters[i % 2].hit(key, 10) for i in range(30)))
    assert results.count(0) == 10
    assert all(0 <= wait <= 61 for wait in results)
    await redis.aclose()


async def test_search_reports_an_unreachable_index() -> None:
    client = AsyncQdrantClient(url="http://127.0.0.1:1", timeout=1, check_compatibility=False)
    scope = AccessScope(uuid.uuid4(), sees_restricted=True)
    with pytest.raises(SearchUnavailableError):
        await VectorStore(client).search(uuid.uuid4(), [0.0], scope, 1)
    await client.close()


async def test_rate_limiter_survives_redis_outage() -> None:
    redis = Redis.from_url("redis://127.0.0.1:1", socket_connect_timeout=0.2)
    limiter = RedisRateLimiter(redis)
    assert await limiter.hit("k", 1) == 0
    assert await limiter.hit("k", 1) > 0
    await redis.aclose()


async def test_document_is_processed_by_a_celery_worker(
    container: Container, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publishes through Redis and consumes with a real worker."""
    from nexus_rag.worker import tasks
    from nexus_rag.worker.celery_app import celery_app

    monkeypatch.setattr(tasks, "get_settings", lambda: settings)
    tasks._models.cache_clear()
    celery_app.conf.broker_url = REDIS_URL
    celery_app.conf.task_default_queue = f"test-{uuid.uuid4().hex}"

    async with container.sessions.begin() as session:
        user = User(email="w@example.com", display_name="W", password_hash="x")
        session.add(user)
        await session.flush()
        kb = KnowledgeBase(
            owner_id=user.id,
            name="KB",
            chunking={},
            retrieval={},
            embedding_model="hashing-384",
            embedding_dimension=384,
        )
        session.add(kb)
        await session.flush()
        data = b"Processed by a worker."
        document = Document(
            knowledge_base_id=kb.id,
            uploader_id=user.id,
            filename="a.txt",
            file_type="txt",
            size_bytes=len(data),
            content_hash="0" * 64,
            storage_key=await container.storage.save(data),
        )
        session.add(document)

    with start_worker(celery_app, pool="solo", perform_ping_check=False):
        await CeleryJobQueue(celery_app).ingest(document.id, 1)
        for _ in range(100):
            async with container.sessions() as session:
                stored = await session.get_one(Document, document.id)
                if stored.status not in ("pending", "processing"):
                    break
            await asyncio.sleep(0.2)
    assert (stored.status, stored.error, stored.chunk_count) == ("ready", None, 1)
