"""Indexes one document version. Safe to retry and safe against concurrent updates."""

import time
import uuid

from sqlalchemy import delete, select, update

from nexus_rag.config import Settings
from nexus_rag.db.base import utcnow
from nexus_rag.db.models import Chunk, Document, DocumentStatus, KnowledgeBase
from nexus_rag.db.session import SessionFactory
from nexus_rag.embeddings.base import Embedder
from nexus_rag.errors import ConflictError, DocumentParseError, NexusError
from nexus_rag.ingestion.chunking import ChunkingConfig, chunk_segments
from nexus_rag.ingestion.parsers import parse_document
from nexus_rag.ingestion.storage import FileStorage
from nexus_rag.ingestion.types import ChunkDraft, ParsedDocument
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.bm25 import encode_document
from nexus_rag.retrieval.store import VectorPoint, VectorStore
from nexus_rag.security.injection import scan_for_injection

log = get_logger(__name__)


def chunk_id(document_id: uuid.UUID, version: int, ordinal: int) -> uuid.UUID:
    return uuid.uuid5(document_id, f"{version}:{ordinal}")


class IngestionService:
    def __init__(
        self,
        settings: Settings,
        sessions: SessionFactory,
        storage: FileStorage,
        store: VectorStore,
        embedder: Embedder,
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._storage = storage
        self._store = store
        self._embedder = embedder

    async def ingest(self, document_id: uuid.UUID, version: int) -> None:
        """Parse, chunk, embed and publish ``version`` of a document.

        Ordering keeps the document searchable throughout an update:
        1. write new vectors, which are invisible because no chunk rows reference them;
        2. in one transaction, swap chunk rows and mark the version as indexed;
        3. delete the old vectors, which step 2 already made unreachable.

        Permanent problems are recorded on the document. Other exceptions propagate so the
        job queue can retry them.
        """
        started = time.perf_counter()
        claimed = await self._claim(document_id, version)
        if claimed is None:
            log.info("ingestion_skipped", document_id=str(document_id), version=version)
            return
        document, knowledge_base = claimed
        try:
            if knowledge_base.embedding_model != self._embedder.model_name:
                raise ConflictError(
                    "The server now uses a different embedding model. Re-index this knowledge base"
                )
            data = await self._storage.load(document.storage_key)
            parsed = parse_document(data, document.file_type, self._settings)
            chunking = ChunkingConfig.model_validate(knowledge_base.chunking)
            drafts = chunk_segments(parsed.segments, chunking)
            if not drafts:
                raise DocumentParseError("The document contains no text")
            published = await self._publish(document, version, parsed, drafts, knowledge_base)
        except NexusError as exc:
            await self.mark_failed(document_id, version, exc.message)
            log.warning("ingestion_failed", document_id=str(document_id), reason=exc.message)
            return
        log.info(
            "ingestion_finished",
            document_id=str(document_id),
            version=version,
            published=published,
            chunks=len(drafts),
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )

    async def _claim(
        self, document_id: uuid.UUID, version: int
    ) -> tuple[Document, KnowledgeBase] | None:
        """Mark the version as processing, unless it was superseded, deleted or finished."""
        async with self._sessions.begin() as session:
            document = await session.get(Document, document_id)
            if document is None or document.version != version:
                return None
            if document.indexed_version == version:
                return None
            document.status = DocumentStatus.PROCESSING
            document.error = None
            knowledge_base = await session.get_one(KnowledgeBase, document.knowledge_base_id)
            return document, knowledge_base

    async def _publish(
        self,
        document: Document,
        version: int,
        parsed: ParsedDocument,
        drafts: list[ChunkDraft],
        knowledge_base: KnowledgeBase,
    ) -> bool:
        kb_id = knowledge_base.id
        ids = [chunk_id(document.id, version, ordinal) for ordinal in range(len(drafts))]
        vectors = await self._embedder.embed_documents([draft.index_text for draft in drafts])
        await self._store.ensure_collection(kb_id, knowledge_base.embedding_dimension)
        await self._store.upsert(
            kb_id,
            [
                VectorPoint(
                    id=point_id,
                    document_id=document.id,
                    version=version,
                    restricted=document.restricted,
                    uploader_id=document.uploader_id,
                    dense=vector,
                    sparse=encode_document(draft.index_text),
                )
                for point_id, draft, vector in zip(ids, drafts, vectors, strict=True)
            ],
        )

        async with self._sessions.begin() as session:
            current = await session.scalar(
                select(Document).where(Document.id == document.id).with_for_update()
            )
            if current is not None and current.restricted != document.restricted:
                # Visibility changed during processing. The lock is held, so the index gets the
                # current value before the passages become visible.
                await self._store.set_restricted(kb_id, document.id, current.restricted)
            if current is not None and current.version == version:
                await session.execute(delete(Chunk).where(Chunk.document_id == document.id))
                session.add_all(
                    Chunk(
                        id=point_id,
                        document_id=document.id,
                        knowledge_base_id=kb_id,
                        version=version,
                        ordinal=ordinal,
                        text=draft.text,
                        section=draft.section,
                        token_count=draft.token_count,
                        page_start=draft.page_start,
                        page_end=draft.page_end,
                        row_start=draft.row_start,
                        row_end=draft.row_end,
                        char_start=draft.char_start,
                        char_end=draft.char_end,
                        injection_flags=scan_for_injection(draft.index_text),
                    )
                    for ordinal, (point_id, draft) in enumerate(zip(ids, drafts, strict=True))
                )
                current.indexed_version = version
                current.status = DocumentStatus.READY
                current.error = None
                current.attributes = parsed.attributes
                current.page_count = parsed.page_count
                current.chunk_count = len(drafts)
                current.token_count = sum(draft.token_count for draft in drafts)
                current.processed_at = utcnow()

        # A later worker can already have staged vectors. Keep those untouched.
        live_version = current.indexed_version if current is not None else None
        if current is None:
            await self._store.delete_document(kb_id, document.id)
        elif live_version == version:
            await self._store.delete_document(kb_id, document.id, before_version=version)
        else:
            await self._store.delete_document(kb_id, document.id, only_version=version)
        return live_version == version

    async def mark_failed(self, document_id: uuid.UUID, version: int, reason: str) -> None:
        """Record a failure. A previously indexed version stays searchable."""
        async with self._sessions.begin() as session:
            await session.execute(
                update(Document)
                .where(Document.id == document_id, Document.version == version)
                .values(status=DocumentStatus.FAILED, error=reason, updated_at=utcnow())
            )

    async def purge(
        self, knowledge_base_id: uuid.UUID, document_id: uuid.UUID, storage_key: str
    ) -> None:
        """Remove derived data of a deleted document."""
        await self._store.delete_document(knowledge_base_id, document_id)
        await self._storage.delete(storage_key)
