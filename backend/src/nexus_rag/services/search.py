"""Retrieval on behalf of an authorized user."""

import asyncio
import uuid
from functools import partial

from sqlalchemy import select

from nexus_rag.db.models import Chunk, Document
from nexus_rag.db.session import SessionFactory
from nexus_rag.errors import ConflictError
from nexus_rag.retrieval.bm25 import SparseEncoding, VisibleBM25
from nexus_rag.retrieval.pipeline import (
    ChunkLoader,
    ChunkRecord,
    RetrievalConfig,
    RetrievalResult,
    Retriever,
)
from nexus_rag.retrieval.store import ScoredId
from nexus_rag.services.access import KnowledgeBaseAccess


def to_record(chunk: Chunk, filename: str) -> ChunkRecord:
    return ChunkRecord(
        id=chunk.id,
        document_id=chunk.document_id,
        filename=filename,
        ordinal=chunk.ordinal,
        text=chunk.text,
        section=chunk.section,
        token_count=chunk.token_count,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        row_start=chunk.row_start,
        row_end=chunk.row_end,
        injection_flags=list(chunk.injection_flags),
    )


def chunk_loader(sessions: SessionFactory, access: KnowledgeBaseAccess) -> ChunkLoader:
    async def load(ids: list[uuid.UUID]) -> dict[uuid.UUID, ChunkRecord]:
        if not ids:
            return {}
        async with sessions() as session:
            rows = await session.execute(
                select(Chunk, Document.filename)
                .join(Document, Document.id == Chunk.document_id)
                .where(
                    Chunk.id.in_(ids),
                    Chunk.version == Document.indexed_version,
                    access.visible_documents(),
                )
            )
            return {chunk.id: to_record(chunk, filename) for chunk, filename in rows}

    return load


class SearchService:
    def __init__(self, sessions: SessionFactory, retriever: Retriever, model_name: str) -> None:
        self._sessions = sessions
        self._retriever = retriever
        self._model_name = model_name

    async def search(
        self, access: KnowledgeBaseAccess, query: str, config: RetrievalConfig
    ) -> RetrievalResult:
        if access.knowledge_base.embedding_model != self._model_name:
            raise ConflictError(
                "This knowledge base was indexed with a different embedding model. "
                "Its owner must re-index it"
            )
        return await self._retriever.retrieve(
            access.knowledge_base.id,
            query,
            config,
            access.scope,
            chunk_loader(self._sessions, access),
            keyword_search=partial(self._search_keywords, access),
        )

    async def _search_keywords(
        self, access: KnowledgeBaseAccess, query: SparseEncoding, limit: int
    ) -> list[ScoredId]:
        if not query.indices:
            return []
        ranking = VisibleBM25(query)
        statement = (
            select(Chunk.id, Chunk.text, Chunk.section)
            .join(Document, Document.id == Chunk.document_id)
            .where(
                Chunk.knowledge_base_id == access.knowledge_base.id,
                Chunk.version == Document.indexed_version,
                access.visible_documents(),
            )
            .execution_options(yield_per=128)
        )
        async with self._sessions() as session:
            # A single SQL cursor fixes visibility and indexed versions for both N and df.
            rows = await session.stream(statement)
            async for batch in rows.partitions():
                await asyncio.to_thread(
                    ranking.add,
                    (
                        (chunk_id, f"{section}\n{text}" if section else text)
                        for chunk_id, text, section in batch
                    ),
                )
        ranked = await asyncio.to_thread(ranking.ranked, limit)
        return [ScoredId(chunk_id, score) for chunk_id, score in ranked]


def effective_config(
    access: KnowledgeBaseAccess, overrides: dict[str, object] | None = None
) -> RetrievalConfig:
    """Knowledge base defaults with per-request overrides applied."""
    return RetrievalConfig.model_validate({**access.knowledge_base.retrieval, **(overrides or {})})
