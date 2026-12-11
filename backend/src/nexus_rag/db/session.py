"""Engine and session factory construction."""

from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

SessionFactory = async_sessionmaker[AsyncSession]


def create_engine(url: str, *, pooled: bool = True) -> AsyncEngine:
    """Create an engine. Celery tasks pass ``pooled=False``: each runs its own event loop,
    and asyncpg connections cannot move between loops."""
    parsed = make_url(url)
    options: dict[str, Any] = {}
    if parsed.get_backend_name() == "sqlite":
        if parsed.database and parsed.database != ":memory:":
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
        options["connect_args"] = {"timeout": 30}
    elif pooled:
        options.update(pool_size=10, max_overflow=10, pool_pre_ping=True, pool_recycle=1800)
    if not pooled:
        options["poolclass"] = NullPool
    engine = create_async_engine(url, **options)

    if parsed.get_backend_name() == "sqlite":

        @event.listens_for(engine.sync_engine, "connect")
        def _configure_sqlite(connection: Any, _record: Any) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    return async_sessionmaker(engine, expire_on_commit=False)
