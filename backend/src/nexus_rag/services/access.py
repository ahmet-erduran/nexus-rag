"""Authorization. Every read or write of knowledge base content goes through here.

A caller without read access gets "not found", so ids cannot be probed for existence.
"""

import uuid
from dataclasses import dataclass
from enum import IntEnum

from sqlalchemy import ColumnElement, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.db.models import (
    Conversation,
    Document,
    KnowledgeBase,
    KnowledgeBaseMember,
    MemberRole,
)
from nexus_rag.errors import NotFoundError, PermissionDeniedError
from nexus_rag.retrieval.store import AccessScope


class Role(IntEnum):
    VIEWER = 1
    EDITOR = 2
    OWNER = 3


_MEMBER_ROLES = {MemberRole.VIEWER.value: Role.VIEWER, MemberRole.EDITOR.value: Role.EDITOR}


@dataclass(slots=True, frozen=True)
class KnowledgeBaseAccess:
    """Proof that ``user_id`` may read ``knowledge_base``, and with what role."""

    knowledge_base: KnowledgeBase
    user_id: uuid.UUID
    role: Role

    @property
    def scope(self) -> AccessScope:
        return AccessScope(self.user_id, sees_restricted=self.role is Role.OWNER)

    def visible_documents(self) -> ColumnElement[bool]:
        """SQL predicate equivalent to the filter applied in the vector index."""
        in_kb = Document.knowledge_base_id == self.knowledge_base.id
        if self.role is Role.OWNER:
            return in_kb & true()
        return in_kb & or_(Document.restricted.is_(False), Document.uploader_id == self.user_id)


async def authorize(
    session: AsyncSession,
    user_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    minimum: Role = Role.VIEWER,
) -> KnowledgeBaseAccess:
    row = (
        await session.execute(
            select(KnowledgeBase, KnowledgeBaseMember.role)
            .outerjoin(
                KnowledgeBaseMember,
                (KnowledgeBaseMember.knowledge_base_id == KnowledgeBase.id)
                & (KnowledgeBaseMember.user_id == user_id),
            )
            .where(KnowledgeBase.id == knowledge_base_id)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Knowledge base not found")
    knowledge_base, member_role = row
    if knowledge_base.owner_id == user_id:
        role = Role.OWNER
    elif member_role is not None:
        role = _MEMBER_ROLES[member_role]
    else:
        raise NotFoundError("Knowledge base not found")
    if role < minimum:
        raise PermissionDeniedError(f"This action needs the {minimum.name.lower()} role")
    return KnowledgeBaseAccess(knowledge_base, user_id, role)


async def authorize_document(
    session: AsyncSession,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    minimum: Role = Role.VIEWER,
) -> tuple[Document, KnowledgeBaseAccess]:
    knowledge_base_id = await session.scalar(
        select(Document.knowledge_base_id).where(Document.id == document_id)
    )
    if knowledge_base_id is None:
        raise NotFoundError("Document not found")
    try:
        access = await authorize(session, user_id, knowledge_base_id)
    except NotFoundError as exc:
        raise NotFoundError("Document not found") from exc
    document = await session.scalar(
        select(Document).where(Document.id == document_id, access.visible_documents())
    )
    if document is None:
        raise NotFoundError("Document not found")
    if access.role < minimum:
        raise PermissionDeniedError(f"This action needs the {minimum.name.lower()} role")
    return document, access


async def authorize_conversation(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> tuple[Conversation, KnowledgeBaseAccess]:
    """Conversations are private to their author, who must still have access to the base."""
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )
    if conversation is None:
        raise NotFoundError("Conversation not found")
    try:
        access = await authorize(session, user_id, conversation.knowledge_base_id)
    except NotFoundError as exc:
        raise NotFoundError("Conversation not found") from exc
    return conversation, access
