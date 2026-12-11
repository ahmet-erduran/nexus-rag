"""Knowledge bases and their members."""

import uuid

from fastapi import APIRouter, status
from sqlalchemy import and_, case, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.api.deps import ContainerDep, SessionDep, UserId
from nexus_rag.api.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
    MemberRequest,
    MemberResponse,
    ReindexResponse,
)
from nexus_rag.db.models import (
    Document,
    DocumentStatus,
    KnowledgeBase,
    KnowledgeBaseMember,
    User,
)
from nexus_rag.errors import ConflictError, NotFoundError, PermissionDeniedError
from nexus_rag.logging import get_logger
from nexus_rag.services.access import KnowledgeBaseAccess, Role, authorize

log = get_logger(__name__)
router = APIRouter(prefix="/knowledge-bases", tags=["knowledge bases"])


async def _response(session: AsyncSession, access: KnowledgeBaseAccess) -> KnowledgeBaseResponse:
    count = await session.scalar(select(func.count()).where(access.visible_documents()))
    return _build(access.knowledge_base, access.role.name.lower(), count or 0)


def _build(kb: KnowledgeBase, role: str, document_count: int) -> KnowledgeBaseResponse:
    return KnowledgeBaseResponse.model_validate(
        {
            "id": kb.id,
            "name": kb.name,
            "description": kb.description,
            "role": role,
            "chunking": kb.chunking,
            "retrieval": kb.retrieval,
            "embedding_model": kb.embedding_model,
            "document_count": document_count,
            "created_at": kb.created_at,
            "updated_at": kb.updated_at,
        }
    )


@router.get("")
async def list_knowledge_bases(user_id: UserId, session: SessionDep) -> list[KnowledgeBaseResponse]:
    owned = KnowledgeBase.owner_id == user_id
    visible = or_(owned, Document.restricted.is_(False), Document.uploader_id == user_id)
    rows = await session.execute(
        select(
            KnowledgeBase,
            case((owned, "owner"), else_=KnowledgeBaseMember.role),
            func.count(Document.id),
        )
        .outerjoin(
            KnowledgeBaseMember,
            and_(
                KnowledgeBaseMember.knowledge_base_id == KnowledgeBase.id,
                KnowledgeBaseMember.user_id == user_id,
            ),
        )
        .outerjoin(Document, and_(Document.knowledge_base_id == KnowledgeBase.id, visible))
        .where(or_(owned, KnowledgeBaseMember.user_id == user_id))
        .group_by(KnowledgeBase.id, KnowledgeBaseMember.role)
        .order_by(KnowledgeBase.created_at.desc())
    )
    return [_build(kb, role, count) for kb, role, count in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    body: KnowledgeBaseCreate, user_id: UserId, session: SessionDep, container: ContainerDep
) -> KnowledgeBaseResponse:
    kb = KnowledgeBase(
        owner_id=user_id,
        name=body.name,
        description=body.description,
        chunking=body.chunking.model_dump(mode="json"),
        retrieval=body.retrieval.model_dump(mode="json"),
        embedding_model=container.embedder.model_name,
        embedding_dimension=await container.embedder.dimension(),
    )
    session.add(kb)
    await session.commit()
    return _build(kb, "owner", 0)


@router.get("/{kb_id}")
async def get_knowledge_base(
    kb_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> KnowledgeBaseResponse:
    return await _response(session, await authorize(session, user_id, kb_id))


@router.patch("/{kb_id}")
async def update_knowledge_base(
    kb_id: uuid.UUID, body: KnowledgeBaseUpdate, user_id: UserId, session: SessionDep
) -> KnowledgeBaseResponse:
    """Chunking changes apply to documents processed afterwards, or to all after a re-index."""
    access = await authorize(session, user_id, kb_id, Role.OWNER)
    for field, value in body.model_dump(mode="json", exclude_none=True).items():
        setattr(access.knowledge_base, field, value)
    await session.commit()
    return await _response(session, access)


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base(
    kb_id: uuid.UUID, user_id: UserId, session: SessionDep, container: ContainerDep
) -> None:
    access = await authorize(session, user_id, kb_id, Role.OWNER)
    keys = list(
        await session.scalars(
            select(Document.storage_key).where(Document.knowledge_base_id == kb_id)
        )
    )
    await session.delete(access.knowledge_base)
    await session.commit()
    # Content is unreachable from here on. Removing derived data can happen later.
    try:
        await container.jobs.drop_knowledge_base(kb_id, keys)
    except Exception:
        log.exception("cleanup_not_queued", knowledge_base_id=str(kb_id))


@router.post("/{kb_id}/reindex", status_code=status.HTTP_202_ACCEPTED)
async def reindex(
    kb_id: uuid.UUID, user_id: UserId, session: SessionDep, container: ContainerDep
) -> ReindexResponse:
    """Re-process every document with the current chunking and embedding settings."""
    access = await authorize(session, user_id, kb_id, Role.OWNER)
    kb = access.knowledge_base
    model_changed = kb.embedding_model != container.embedder.model_name
    documents = list(
        await session.scalars(
            select(Document).where(Document.knowledge_base_id == kb_id).with_for_update()
        )
    )
    for document in documents:
        document.version += 1
        document.status = DocumentStatus.PENDING
        document.error = None
    if model_changed:
        kb.embedding_model = container.embedder.model_name
        kb.embedding_dimension = await container.embedder.dimension()
    await session.commit()
    if model_changed:
        # Vector sizes may differ, so the old collection cannot be reused. Search returns
        # nothing until documents are processed again.
        await container.store.drop_collection(kb_id)
    for document in documents:
        await container.jobs.ingest(document.id, document.version)
    return ReindexResponse(documents=len(documents))


@router.get("/{kb_id}/members")
async def list_members(
    kb_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> list[MemberResponse]:
    access = await authorize(session, user_id, kb_id)
    owner = await session.get_one(User, access.knowledge_base.owner_id)
    rows = await session.execute(
        select(User, KnowledgeBaseMember.role)
        .join(KnowledgeBaseMember, KnowledgeBaseMember.user_id == User.id)
        .where(KnowledgeBaseMember.knowledge_base_id == kb_id)
        .order_by(User.email)
    )
    return [
        MemberResponse(user_id=u.id, email=u.email, display_name=u.display_name, role=role)
        for u, role in [(owner, "owner"), *rows.tuples()]
    ]


@router.put("/{kb_id}/members")
async def set_member(
    kb_id: uuid.UUID, body: MemberRequest, user_id: UserId, session: SessionDep
) -> MemberResponse:
    access = await authorize(session, user_id, kb_id, Role.OWNER)
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None:
        raise NotFoundError("No account uses this e-mail")
    if user.id == access.knowledge_base.owner_id:
        raise ConflictError("The owner's role cannot be changed")
    await session.merge(
        KnowledgeBaseMember(knowledge_base_id=kb_id, user_id=user.id, role=body.role)
    )
    await session.commit()
    return MemberResponse(
        user_id=user.id, email=user.email, display_name=user.display_name, role=body.role
    )


@router.delete("/{kb_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    kb_id: uuid.UUID, member_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> None:
    """Owners can remove anyone; members can remove themselves."""
    access = await authorize(session, user_id, kb_id)
    if access.role is not Role.OWNER and member_id != user_id:
        raise PermissionDeniedError("This action needs the owner role")
    await session.execute(
        delete(KnowledgeBaseMember).where(
            KnowledgeBaseMember.knowledge_base_id == kb_id,
            KnowledgeBaseMember.user_id == member_id,
        )
    )
    await session.commit()
