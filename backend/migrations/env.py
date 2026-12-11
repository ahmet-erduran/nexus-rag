"""Alembic environment. The database URL always comes from application settings."""

import asyncio
from typing import Any, Literal

from alembic import context
from sqlalchemy.engine import Connection

from nexus_rag.config import get_settings
from nexus_rag.db import models  # noqa: F401  (registers tables)
from nexus_rag.db.base import Base, UtcDateTime
from nexus_rag.db.session import create_engine


def _render_item(kind: str, item: Any, _context: Any) -> str | Literal[False]:
    """Write plain SQL types, so old migrations never depend on current application code."""
    return "sa.DateTime(timezone=True)" if isinstance(item, UtcDateTime) else False


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        render_item=_render_item,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_online() -> None:
    url = context.config.attributes.get("database_url") or get_settings().database_url
    engine = create_engine(url, pooled=False)
    try:
        async with engine.connect() as connection:
            sqlite = connection.dialect.name == "sqlite"
            if sqlite:
                # Batch migrations rebuild referenced tables. Keep child rows and make DDL atomic.
                await connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
                await connection.commit()
                await connection.exec_driver_sql("BEGIN")
            await connection.run_sync(_run)
            if sqlite and (await connection.exec_driver_sql("PRAGMA foreign_key_check")).first():
                raise RuntimeError("SQLite migration would leave invalid foreign keys")
            await connection.commit()
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline SQL generation is not supported; run against a database.")
asyncio.run(_run_online())
