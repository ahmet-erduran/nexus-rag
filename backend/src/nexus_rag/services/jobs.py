"""Background job queues behind one interface."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, Protocol

from celery import Celery

from nexus_rag.logging import get_logger

log = get_logger(__name__)


class JobQueue(Protocol):
    async def ingest(self, document_id: uuid.UUID, version: int) -> None: ...
    async def purge(
        self, knowledge_base_id: uuid.UUID, document_id: uuid.UUID, storage_key: str
    ) -> None: ...
    async def drop_knowledge_base(
        self, knowledge_base_id: uuid.UUID, storage_keys: list[str]
    ) -> None: ...
    async def evaluate(self, run_id: uuid.UUID) -> None: ...


class CeleryJobQueue:
    """Publishing blocks on the broker, so it runs in a thread."""

    def __init__(self, app: Celery) -> None:
        self._app = app

    async def _send(self, name: str, *args: Any) -> None:
        await asyncio.to_thread(self._app.send_task, name, args=list(args))

    async def ingest(self, document_id: uuid.UUID, version: int) -> None:
        await self._send("nexus.ingest", str(document_id), version)

    async def purge(
        self, knowledge_base_id: uuid.UUID, document_id: uuid.UUID, storage_key: str
    ) -> None:
        await self._send("nexus.purge", str(knowledge_base_id), str(document_id), storage_key)

    async def drop_knowledge_base(
        self, knowledge_base_id: uuid.UUID, storage_keys: list[str]
    ) -> None:
        await self._send("nexus.drop_knowledge_base", str(knowledge_base_id), storage_keys)

    async def evaluate(self, run_id: uuid.UUID) -> None:
        await self._send("nexus.evaluate", str(run_id))


class InlineJobQueue:
    """Runs jobs as asyncio tasks in this process, for tests and single-process use.

    Jobs run one at a time and are lost if the process stops.
    """

    def __init__(self, handlers: dict[str, Callable[..., Awaitable[None]]]) -> None:
        self._handlers = handlers
        self._tasks: set[asyncio.Task[None]] = set()
        self._lock = asyncio.Lock()

    def _start(self, coroutine: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _run(self, name: str, *args: Any) -> None:
        async with self._lock:
            try:
                await self._handlers[name](*args)
            except Exception:
                log.exception("inline_job_failed", job=name)

    async def drain(self) -> None:
        """Wait until all submitted jobs finished."""
        while self._tasks:
            await asyncio.gather(*self._tasks)
            # Finished tasks leave the set in a callback, which needs a turn of the event loop.
            await asyncio.sleep(0)

    async def ingest(self, document_id: uuid.UUID, version: int) -> None:
        self._start(self._run("ingest", document_id, version))

    async def purge(
        self, knowledge_base_id: uuid.UUID, document_id: uuid.UUID, storage_key: str
    ) -> None:
        self._start(self._run("purge", knowledge_base_id, document_id, storage_key))

    async def drop_knowledge_base(
        self, knowledge_base_id: uuid.UUID, storage_keys: list[str]
    ) -> None:
        self._start(self._run("drop_knowledge_base", knowledge_base_id, storage_keys))

    async def evaluate(self, run_id: uuid.UUID) -> None:
        self._start(self._run("evaluate", run_id))
