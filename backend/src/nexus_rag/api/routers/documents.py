"""Document upload, lifecycle and source previews."""

import hashlib
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Form, Query, Response, UploadFile, status
from qdrant_client.http.exceptions import ApiException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.api.deps import ContainerDep, SessionDep, UploadUserId, UserId
from nexus_rag.api.schemas import (
    ChunkContextResponse,
    ChunkResponse,
    DocumentResponse,
    DocumentUpdate,
    Page,
    UploadResponse,
)
from nexus_rag.container import Container
from nexus_rag.db.models import Chunk, Document, DocumentStatus
from nexus_rag.errors import (
    ConflictError,
    FileTooLargeError,
    NotFoundError,
    PermissionDeniedError,
    SearchUnavailableError,
)
from nexus_rag.ingestion.validation import detect_file_type, sanitize_filename, validate_content
from nexus_rag.logging import get_logger
from nexus_rag.services.access import Role, authorize, authorize_document

log = get_logger(__name__)
router = APIRouter(tags=["documents"])


async def _read_upload(file: UploadFile, container: Container) -> tuple[str, str, bytes, str]:
    """Validate an upload. Returns filename, type, content and content hash."""
    filename = sanitize_filename(file.filename)
    file_type = detect_file_type(filename)
    limit = container.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise FileTooLargeError(f"Files can be at most {limit // (1024 * 1024)} MB")
    validate_content(data, file_type, container.settings)
    return filename, file_type, data, hashlib.sha256(data).hexdigest()


async def _enqueue(container: Container, document: Document) -> None:
    try:
        await container.jobs.ingest(document.id, document.version)
    except Exception:
        # Without this the document would wait forever for a job that does not exist.
        log.exception("ingestion_not_queued", document_id=str(document.id))
        await container.ingestion.mark_failed(
            document.id, document.version, "The processing queue is unavailable. Try again later"
        )


async def _sync_visibility(
    session: AsyncSession, container: Container, kb_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    """Copy the committed visibility to the index while no other request can change it."""
    restricted = await session.scalar(
        select(Document.restricted).where(Document.id == document_id).with_for_update()
    )
    if restricted is not None:
        await container.store.set_restricted(kb_id, document_id, restricted)
    await session.commit()


@router.get("/knowledge-bases/{kb_id}/documents")
async def list_documents(
    kb_id: uuid.UUID,
    user_id: UserId,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DocumentResponse]:
    access = await authorize(session, user_id, kb_id)
    visible = access.visible_documents()
    total = await session.scalar(select(func.count()).where(visible))
    rows = await session.scalars(
        select(Document)
        .where(visible)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(limit)
        .offset(offset)
    )
    return Page(items=[DocumentResponse.model_validate(d) for d in rows], total=total or 0)


@router.post("/knowledge-bases/{kb_id}/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    kb_id: uuid.UUID,
    file: UploadFile,
    user_id: UploadUserId,
    session: SessionDep,
    container: ContainerDep,
    restricted: Annotated[bool, Form()] = False,
) -> UploadResponse:
    access = await authorize(session, user_id, kb_id, Role.EDITOR)
    filename, file_type, data, content_hash = await _read_upload(file, container)

    async def existing() -> UploadResponse | None:
        query = select(Document).where(
            Document.knowledge_base_id == kb_id,
            Document.content_hash == content_hash,
            Document.restricted.is_(restricted),
        )
        if restricted:
            query = query.where(Document.uploader_id == user_id)
        found = await session.scalar(query)
        if found is None:
            return None
        return UploadResponse(document=DocumentResponse.model_validate(found), duplicate=True)

    if duplicate := await existing():
        return duplicate
    count = await session.scalar(select(func.count()).where(access.visible_documents()))
    if (count or 0) >= container.settings.max_documents_per_kb:
        raise ConflictError("This knowledge base has reached its document limit")

    storage_key = await container.storage.save(data)
    document = Document(
        knowledge_base_id=kb_id,
        uploader_id=user_id,
        filename=filename,
        file_type=file_type,
        size_bytes=len(data),
        content_hash=content_hash,
        storage_key=storage_key,
        restricted=restricted,
    )
    session.add(document)
    try:
        await session.commit()
    except IntegrityError as exc:
        # The same file arrived twice at once; the unique constraint picked the winner.
        await session.rollback()
        await container.storage.delete(storage_key)
        await authorize(session, user_id, kb_id, Role.EDITOR)
        if duplicate := await existing():
            return duplicate
        raise ConflictError("The document could not be saved") from exc
    response = UploadResponse(document=DocumentResponse.model_validate(document), duplicate=False)
    await _enqueue(container, document)
    return response


@router.get("/documents/{document_id}")
async def get_document(
    document_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> DocumentResponse:
    document, _ = await authorize_document(session, user_id, document_id)
    return DocumentResponse.model_validate(document)


@router.patch("/documents/{document_id}")
async def update_document(
    document_id: uuid.UUID,
    body: DocumentUpdate,
    user_id: UserId,
    session: SessionDep,
    container: ContainerDep,
) -> DocumentResponse:
    """Restrict a document to its uploader and the owner, or share it with all members."""
    document, access = await authorize_document(session, user_id, document_id)
    if access.role is not Role.OWNER and document.uploader_id != user_id:
        raise PermissionDeniedError("Only the uploader or the owner can change visibility")
    kb_id = document.knowledge_base_id
    # The lock keeps concurrent changes from leaving the index with the older value.
    await session.refresh(document, with_for_update=True)
    try:
        if body.restricted:
            # The index comes first. If it lagged behind, members would get no hidden text, but
            # missing results would tell them which questions a hidden passage matches.
            await container.store.set_restricted(kb_id, document_id, True)
        document.restricted = body.restricted
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            await _sync_visibility(session, container, kb_id, document_id)
            raise ConflictError("The target visibility already contains this content") from exc
        if not body.restricted:
            await _sync_visibility(session, container, kb_id, document_id)
    except ApiException as exc:
        raise SearchUnavailableError("The search index is unavailable. Try again") from exc
    return DocumentResponse.model_validate(document)


@router.put("/documents/{document_id}/content", status_code=status.HTTP_202_ACCEPTED)
async def replace_document(
    document_id: uuid.UUID,
    file: UploadFile,
    user_id: UploadUserId,
    session: SessionDep,
    container: ContainerDep,
) -> DocumentResponse:
    """Upload a new version. The old one stays searchable until the new one is ready."""
    document, access = await authorize_document(session, user_id, document_id, Role.EDITOR)
    filename, file_type, data, content_hash = await _read_upload(file, container)
    # A concurrent visibility change may have made the document inaccessible.
    await session.refresh(document, with_for_update=True)
    if document.restricted and access.role is not Role.OWNER and document.uploader_id != user_id:
        raise NotFoundError("Document not found")
    if content_hash == document.content_hash and document.status != DocumentStatus.FAILED:
        return DocumentResponse.model_validate(document)
    new_key = await container.storage.save(data)
    old_key = document.storage_key
    document.filename = filename
    document.file_type = file_type
    document.size_bytes = len(data)
    document.content_hash = content_hash
    document.storage_key = new_key
    document.version += 1
    document.status = DocumentStatus.PENDING
    document.error = None
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        await container.storage.delete(new_key)
        raise ConflictError("Another document already has this content") from exc
    await container.storage.delete(old_key)
    response = DocumentResponse.model_validate(document)
    await _enqueue(container, document)
    return response


@router.post("/documents/{document_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(
    document_id: uuid.UUID, user_id: UserId, session: SessionDep, container: ContainerDep
) -> DocumentResponse:
    document, _ = await authorize_document(session, user_id, document_id, Role.EDITOR)
    await session.refresh(document, with_for_update=True)
    document.version += 1
    document.status = DocumentStatus.PENDING
    document.error = None
    await session.commit()
    response = DocumentResponse.model_validate(document)
    await _enqueue(container, document)
    return response


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID, user_id: UserId, session: SessionDep, container: ContainerDep
) -> None:
    document, _ = await authorize_document(session, user_id, document_id, Role.EDITOR)
    await session.delete(document)
    await session.commit()
    # Chunk rows are gone, so the passages can no longer be returned by any search.
    try:
        await container.jobs.purge(document.knowledge_base_id, document.id, document.storage_key)
    except Exception:
        log.exception("cleanup_not_queued", document_id=str(document_id))


@router.get("/documents/{document_id}/download")
async def download_document(
    document_id: uuid.UUID, user_id: UserId, session: SessionDep, container: ContainerDep
) -> Response:
    document, _ = await authorize_document(session, user_id, document_id)
    data = await container.storage.load(document.storage_key)
    # Always an opaque attachment: serving user HTML inline would allow stored XSS.
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.filename)}"},
    )


@router.get("/documents/{document_id}/chunks")
async def list_chunks(
    document_id: uuid.UUID,
    user_id: UserId,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ChunkResponse]:
    document, _ = await authorize_document(session, user_id, document_id)
    total = await session.scalar(select(func.count()).where(Chunk.document_id == document.id))
    rows = await session.scalars(
        select(Chunk)
        .where(Chunk.document_id == document.id)
        .order_by(Chunk.ordinal)
        .limit(limit)
        .offset(offset)
    )
    return Page(items=[ChunkResponse.model_validate(c) for c in rows], total=total or 0)


@router.get("/chunks/{chunk_id}")
async def get_chunk(
    chunk_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> ChunkContextResponse:
    """A cited passage with its neighbours. Access is checked now, not when it was cited."""
    chunk = await session.get(Chunk, chunk_id)
    if chunk is None:
        raise NotFoundError("This passage no longer exists. The document was changed or deleted")
    try:
        document, _ = await authorize_document(session, user_id, chunk.document_id)
    except NotFoundError as exc:
        raise NotFoundError(
            "This passage no longer exists. The document was changed or deleted"
        ) from exc
    neighbours = {
        row.ordinal: ChunkResponse.model_validate(row)
        for row in await session.scalars(
            select(Chunk).where(
                Chunk.document_id == document.id,
                Chunk.ordinal.in_([chunk.ordinal - 1, chunk.ordinal + 1]),
            )
        )
    }
    return ChunkContextResponse(
        filename=document.filename,
        file_type=document.file_type,
        chunk=ChunkResponse.model_validate(chunk),
        before=neighbours.get(chunk.ordinal - 1),
        after=neighbours.get(chunk.ordinal + 1),
    )
