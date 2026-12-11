"""Shared fixtures.

By default everything runs in-process: SQLite, embedded Qdrant, inline jobs and hashing
embeddings. Set NEXUS_TEST_DATABASE_URL, NEXUS_TEST_QDRANT_URL and NEXUS_TEST_REDIS_URL to run
the same integration tests against real services.
"""

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from qdrant_client import AsyncQdrantClient
from sqlalchemy import text

from nexus_rag.api.app import create_app
from nexus_rag.config import Settings
from nexus_rag.container import Container, build_container
from nexus_rag.db.base import Base
from nexus_rag.services.jobs import InlineJobQueue
from tests.stub_llm import StubLLM

DATABASE_URL = os.environ.get("NEXUS_TEST_DATABASE_URL")
QDRANT_URL = os.environ.get("NEXUS_TEST_QDRANT_URL")
REDIS_URL = os.environ.get("NEXUS_TEST_REDIS_URL")
PASSWORD = "correct horse battery"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if not (DATABASE_URL and QDRANT_URL and REDIS_URL):
        skip = pytest.mark.skip(reason="needs NEXUS_TEST_DATABASE_URL, _QDRANT_URL and _REDIS_URL")
        for item in items:
            if "services" in item.keywords:
                item.add_marker(skip)
    if not os.environ.get("NEXUS_TEST_MODELS"):
        skip = pytest.mark.skip(reason="needs NEXUS_TEST_MODELS=1 and model weights")
        for item in items:
            if "models" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    if DATABASE_URL:
        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        config.attributes["database_url"] = DATABASE_URL
        command.upgrade(config, "head")


@pytest.fixture
def stub_llm() -> Iterator[StubLLM]:
    stub = StubLLM()
    yield stub
    stub.close()


@pytest.fixture
def settings(tmp_path: Path, stub_llm: StubLLM) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        data_dir=tmp_path,
        database_url=DATABASE_URL or f"sqlite+aiosqlite:///{tmp_path.as_posix()}/test.db",
        qdrant_url=QDRANT_URL or ":memory:",
        redis_url="",
        job_backend="inline",
        embedding_backend="hashing",
        reranker_backend="overlap",
        cookie_secure=False,
        rate_limit_enabled=False,
        max_upload_bytes=1024 * 1024,
        llm_private_hosts=[stub_llm.address],
    )


@pytest.fixture
async def container(settings: Settings) -> AsyncIterator[Container]:
    container = build_container(settings, pooled=DATABASE_URL is None)
    async with container.engine.begin() as connection:
        if DATABASE_URL:
            tables = ", ".join(Base.metadata.tables)
            await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
        else:
            await connection.run_sync(Base.metadata.create_all)
    yield container
    if QDRANT_URL:
        # The app's shutdown has already closed the container's own client.
        qdrant = AsyncQdrantClient(url=QDRANT_URL)
        for collection in (await qdrant.get_collections()).collections:
            if collection.name.startswith("kb_"):
                await qdrant.delete_collection(collection.name)
        await qdrant.close()
    await container.close()


@dataclass
class ApiUser:
    """An authenticated API client with helpers for common steps."""

    client: httpx.AsyncClient
    container: Container
    id: uuid.UUID
    email: str

    async def create_kb(self, **fields: Any) -> str:
        response = await self.client.post("/api/v1/knowledge-bases", json={"name": "KB", **fields})
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    async def upload(
        self, kb_id: str, name: str, content: str | bytes, *, restricted: bool = False
    ) -> dict[str, Any]:
        """Upload, wait for processing, and return the document."""
        data = content.encode() if isinstance(content, str) else content
        response = await self.client.post(
            f"/api/v1/knowledge-bases/{kb_id}/documents",
            files={"file": (name, data)},
            data={"restricted": str(restricted).lower()},
        )
        assert response.status_code == 202, response.text
        await self.settle()
        document = await self.client.get(f"/api/v1/documents/{response.json()['document']['id']}")
        return dict(document.json())

    async def settle(self) -> None:
        assert isinstance(self.container.jobs, InlineJobQueue)
        await self.container.jobs.drain()

    async def search(self, kb_id: str, query: str, **overrides: Any) -> list[dict[str, Any]]:
        response = await self.client.post(
            f"/api/v1/knowledge-bases/{kb_id}/retrieve",
            json={"query": query, "overrides": overrides},
        )
        assert response.status_code == 200, response.text
        return list(response.json()["hits"])


@pytest.fixture
async def app(container: Container) -> AsyncIterator[Any]:
    application = create_app(container=container)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def anonymous(app: Any) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
async def make_user(app: Any, container: Container) -> AsyncIterator[Any]:
    clients: list[httpx.AsyncClient] = []

    async def factory(name: str) -> ApiUser:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        email = f"{name}@example.com"
        response = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "display_name": name.title(), "password": PASSWORD},
        )
        assert response.status_code == 201, response.text
        session = response.json()
        client.headers["Authorization"] = f"Bearer {session['access_token']}"
        return ApiUser(client, container, uuid.UUID(session["user"]["id"]), email)

    yield factory
    for client in clients:
        await client.aclose()


@pytest.fixture
async def alice(make_user: Any) -> ApiUser:
    user: ApiUser = await make_user("alice")
    return user


@pytest.fixture
async def bob(make_user: Any) -> ApiUser:
    user: ApiUser = await make_user("bob")
    return user
