"""The in-process job queue."""

import asyncio
import uuid

import pytest

from nexus_rag.services.jobs import InlineJobQueue


async def test_drain_yields_to_the_event_loop() -> None:
    """A finished task leaves the queue only when the loop runs its callback."""

    async def purge(*_: object) -> None:
        return None

    queue = InlineJobQueue({"purge": purge})
    gathers = 0
    original = asyncio.gather

    def counted(*args: asyncio.Task[None]) -> object:
        nonlocal gathers
        gathers += 1
        # Without this, a regression would block the loop forever instead of failing.
        assert gathers < 10, "drain() does not let the event loop run"
        return original(*args)

    await queue.purge(uuid.uuid4(), uuid.uuid4(), "key")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(asyncio, "gather", counted)
        # Starts in the same loop iteration in which the job finishes.
        await asyncio.create_task(queue.drain())
    assert gathers == 1
