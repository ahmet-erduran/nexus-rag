"""SQLite migration preserves existing document and chunk rows."""

import asyncio
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from nexus_rag.db.models import Chunk, Document, KnowledgeBase, User
from nexus_rag.db.session import create_engine, create_session_factory


async def test_deduplication_migration_preserves_indexed_passages(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'migration.db').as_posix()}"
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    config.attributes["database_url"] = url
    await asyncio.to_thread(command.upgrade, config, "0001")

    engine = create_engine(url)
    sessions = create_session_factory(engine)
    passage_id = uuid.uuid4()
    try:
        async with sessions.begin() as session:
            owner = User(email="owner@example.com", display_name="Owner", password_hash="test")
            session.add(owner)
            await session.flush()
            kb = KnowledgeBase(
                owner_id=owner.id,
                name="Legacy",
                embedding_model="hashing-384",
                embedding_dimension=384,
            )
            session.add(kb)
            await session.flush()
            fields = {
                "knowledge_base_id": kb.id,
                "uploader_id": owner.id,
                "filename": "legacy.txt",
                "file_type": "txt",
                "size_bytes": 6,
                "content_hash": "a" * 64,
            }
            document = Document(**fields, storage_key="legacy", restricted=True, indexed_version=1)
            session.add(document)
            await session.flush()
            session.add(
                Chunk(
                    id=passage_id,
                    document_id=document.id,
                    knowledge_base_id=kb.id,
                    version=1,
                    ordinal=0,
                    text="legacy",
                    token_count=1,
                    char_start=0,
                    char_end=6,
                )
            )

        await asyncio.to_thread(command.upgrade, config, "head")
        async with sessions.begin() as session:
            passage = await session.get_one(Chunk, passage_id)
            assert (passage.document_id, passage.text) == (document.id, "legacy")
            session.add(Document(**fields, storage_key="shared", restricted=False))

        # Downgrading after legal cross-scope copies exist must fail without removing them.
        with pytest.raises(IntegrityError):
            await asyncio.to_thread(command.downgrade, config, "0001")
        await asyncio.to_thread(command.check, config)
        async with sessions() as session:
            assert await session.get(Chunk, passage_id) is not None
            assert await session.scalar(select(func.count(Document.id))) == 2
    finally:
        await engine.dispose()
