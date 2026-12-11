"""Retrieval debugging, streaming chat and conversations."""

import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from nexus_rag.api.deps import ChatUserId, ContainerDep, RetrieveUserId, SessionDep, UserId
from nexus_rag.api.schemas import (
    ChatRequest,
    ContextResponse,
    ConversationDetail,
    ConversationResponse,
    EvidenceResponse,
    HitResponse,
    MessageResponse,
    RetrieveRequest,
    RetrieveResponse,
    StageResponse,
    StageResult,
)
from nexus_rag.db.models import Conversation, Message
from nexus_rag.errors import NexusError
from nexus_rag.generation.context import build_context, describe_location
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.text import analyze
from nexus_rag.services.access import Role, authorize, authorize_conversation
from nexus_rag.services.chat import HIDDEN_ANSWER, ChatEvent, hidden_answers
from nexus_rag.services.model_configs import resolve_spec
from nexus_rag.services.search import chunk_loader, effective_config

log = get_logger(__name__)
router = APIRouter(tags=["chat"])


@router.post("/knowledge-bases/{kb_id}/retrieve")
async def retrieve(
    kb_id: uuid.UUID,
    body: RetrieveRequest,
    user_id: RetrieveUserId,
    session: SessionDep,
    container: ContainerDep,
) -> RetrieveResponse:
    """Run retrieval only and return every intermediate result."""
    access = await authorize(session, user_id, kb_id)
    config = effective_config(access, body.overrides.values())
    # The search takes a connection of its own. Holding this one could exhaust the pool.
    await session.close()
    result = await container.search.search(access, body.query, config)
    context = build_context(result.hits, config.context_token_budget)
    candidate_ids = list({hit.id for stage in result.stages for hit in stage.results})
    candidates = await chunk_loader(container.sessions, access)(candidate_ids)
    return RetrieveResponse(
        config=config,
        query_terms=analyze(body.query),
        hits=[
            HitResponse(
                chunk_id=hit.chunk.id,
                document_id=hit.chunk.document_id,
                filename=hit.chunk.filename,
                location=describe_location(hit.chunk),
                section=hit.chunk.section,
                text=hit.chunk.text,
                token_count=hit.chunk.token_count,
                rank=hit.rank,
                scores=hit.scores,
                injection_flags=hit.chunk.injection_flags,
            )
            for hit in result.hits
        ],
        stages=[
            StageResponse(
                name=stage.name,
                duration_ms=stage.duration_ms,
                results=[
                    StageResult(chunk_id=hit.id, rank=rank, score=hit.score)
                    for rank, hit in enumerate(stage.results, start=1)
                ],
            )
            for stage in result.stages
        ],
        candidates={
            chunk_id: f"{record.filename} #{record.ordinal + 1}"
            for chunk_id, record in candidates.items()
        },
        evidence=EvidenceResponse.model_validate(result.evidence),
        context=ContextResponse(
            text=context.text,
            token_count=context.token_count,
            token_budget=config.context_token_budget,
            skipped_duplicates=context.skipped_duplicates,
            skipped_budget=context.skipped_budget,
        ),
        total_ms=result.total_ms,
        # For members, this number could reveal that hidden passages match the query.
        dropped=result.dropped if access.role is Role.OWNER else 0,
    )


def _sse(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _stream(events: AsyncIterator[ChatEvent]) -> AsyncIterator[str]:
    """Serialize events. Once streaming has begun, errors can only be sent as events."""
    try:
        async for event in events:
            yield _sse(event.name, event.data)
    except NexusError as exc:
        yield _sse("error", {"code": exc.code, "message": exc.message})
    except Exception:
        log.exception("chat_stream_failed")
        yield _sse("error", {"code": "internal_error", "message": "Something went wrong"})


@router.post("/knowledge-bases/{kb_id}/chat")
async def chat(
    kb_id: uuid.UUID,
    body: ChatRequest,
    user_id: ChatUserId,
    session: SessionDep,
    container: ContainerDep,
) -> StreamingResponse:
    """Answer a question as server-sent events: ``sources``, ``token``..., ``done``."""
    access = await authorize(session, user_id, kb_id)
    conversation = None
    if body.conversation_id is not None:
        conversation, _ = await authorize_conversation(session, user_id, body.conversation_id)
    config = effective_config(access, body.overrides.values())
    spec = await resolve_spec(session, user_id, container.cipher, body.model_config_id)
    # Generation can take minutes; do not hold a pooled connection meanwhile.
    await session.close()
    events = container.chat.ask(access, body.question, config, spec, conversation)
    return StreamingResponse(
        _stream(events),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


@router.get("/knowledge-bases/{kb_id}/conversations")
async def list_conversations(
    kb_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> list[ConversationResponse]:
    await authorize(session, user_id, kb_id)
    rows = await session.scalars(
        select(Conversation)
        .where(Conversation.knowledge_base_id == kb_id, Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    )
    return [ConversationResponse.model_validate(row) for row in rows]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> ConversationDetail:
    conversation, access = await authorize_conversation(session, user_id, conversation_id)
    messages = list(
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        )
    )
    hidden = await hidden_answers(session, access, messages)
    responses = [MessageResponse.model_validate(message) for message in messages]
    for response in responses:
        if response.id in hidden:
            response.content = HIDDEN_ANSWER
            response.citations = []
            response.metrics = {}
    return ConversationDetail(
        **ConversationResponse.model_validate(conversation).model_dump(),
        messages=responses,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> None:
    conversation, _ = await authorize_conversation(session, user_id, conversation_id)
    await session.delete(conversation)
    await session.commit()
