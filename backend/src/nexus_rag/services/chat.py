"""One chat turn: authorize, retrieve, answer, persist."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from nexus_rag.config import Settings
from nexus_rag.db.base import utcnow
from nexus_rag.db.models import Conversation, Document, Message, UsageEvent
from nexus_rag.db.session import SessionFactory
from nexus_rag.errors import ConflictError, ProviderError
from nexus_rag.generation.context import ContextSource, describe_location
from nexus_rag.generation.pricing import estimate_cost
from nexus_rag.generation.service import Answer, AnswerService, trim_history
from nexus_rag.generation.types import ChatMessage, ModelSpec, Usage
from nexus_rag.logging import get_logger
from nexus_rag.retrieval.pipeline import RetrievalConfig
from nexus_rag.security.ssrf import assert_safe_url
from nexus_rag.services.access import KnowledgeBaseAccess
from nexus_rag.services.search import SearchService

log = get_logger(__name__)
SNIPPET_CHARS = 280
HIDDEN_ANSWER = "This earlier answer is hidden because its source access cannot be verified."


async def hidden_answers(
    session: AsyncSession, access: KnowledgeBaseAccess, messages: list[Message]
) -> set[uuid.UUID]:
    """Recheck sources before displaying an answer or forwarding it to a model."""
    sources: dict[uuid.UUID, set[uuid.UUID]] = {}
    for message in messages:
        if message.role == "assistant" and not message.refused:
            sources[message.id] = {
                uuid.UUID(source_id) for source_id in message.metrics.get("source_document_ids", [])
            }
    document_ids = {document_id for ids in sources.values() for document_id in ids}
    visible = (
        set(
            await session.scalars(
                select(Document.id).where(Document.id.in_(document_ids), access.visible_documents())
            )
        )
        if document_ids
        else set()
    )
    return {message_id for message_id, ids in sources.items() if not ids or ids - visible}


@dataclass(slots=True, frozen=True)
class ChatEvent:
    name: str
    data: dict[str, Any]


def source_payload(source: ContextSource) -> dict[str, Any]:
    chunk = source.hit.chunk
    text = chunk.text
    return {
        "number": source.number,
        "chunk_id": str(chunk.id),
        "document_id": str(chunk.document_id),
        "filename": chunk.filename,
        "location": describe_location(chunk),
        "section": chunk.section,
        "snippet": text if len(text) <= SNIPPET_CHARS else text[:SNIPPET_CHARS].rstrip() + "…",
        "injection_flags": chunk.injection_flags,
    }


class ChatService:
    def __init__(
        self,
        settings: Settings,
        sessions: SessionFactory,
        search: SearchService,
        answers: AnswerService,
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._search = search
        self._answers = answers

    async def ask(
        self,
        access: KnowledgeBaseAccess,
        question: str,
        config: RetrievalConfig,
        spec: ModelSpec,
        conversation: Conversation | None,
    ) -> AsyncIterator[ChatEvent]:
        """Yield ``sources``, then ``token`` events, then ``done``.

        The turn is saved only once it is complete, so a failed or abandoned request never
        leaves a question without an answer in the history.
        """
        if conversation and conversation.knowledge_base_id != access.knowledge_base.id:
            raise ConflictError("The conversation belongs to a different knowledge base")
        if spec.base_url:
            await assert_safe_url(spec.base_url, self._settings.llm_private_hosts)
        history, history_sources = await self._history(access, conversation)
        query, rewrite_usage = await self._rewrite(question, history, spec)
        retrieval = await self._search.search(access, query, config)
        context = self._answers.prepare(retrieval, config.context_token_budget)
        sources = [source_payload(source) for source in context.sources]
        yield ChatEvent("sources", {"query": query, "sources": sources})

        answer: Answer | None = None
        async for item in self._answers.stream(question, context, history, spec):
            if isinstance(item, Answer):
                answer = item
            else:
                yield ChatEvent("token", {"text": item})
        assert answer is not None  # noqa: S101 - contract of AnswerService.stream

        usage = Usage(
            answer.usage.input_tokens + rewrite_usage.input_tokens,
            answer.usage.output_tokens + rewrite_usage.output_tokens,
            answer.usage.reported and rewrite_usage.reported,
        )
        metrics: dict[str, Any] = {
            "provider": spec.provider.value,
            "model": spec.model,
            "search_query": query,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "tokens_reported": usage.reported,
            "cost_usd": estimate_cost(spec, usage),
            "retrieval_ms": round(retrieval.total_ms, 1),
            "generation_ms": round(answer.generation_ms, 1),
            "first_token_ms": (
                round(answer.first_token_ms, 1) if answer.first_token_ms is not None else None
            ),
            "context_tokens": answer.context_tokens,
            "evidence_signal": retrieval.evidence.signal,
            "evidence_score": round(retrieval.evidence.score, 4),
            "evidence_threshold": retrieval.evidence.threshold,
            "refusal_reason": answer.refusal_reason,
            "invalid_citations": answer.invalid_citations,
            "uncited_claims": answer.uncited_claims,
            "source_document_ids": sorted(
                history_sources | {source["document_id"] for source in sources}
            ),
        }
        citations = [source for source in sources if source["number"] in answer.cited]
        conversation_id, message_id = await self._save(
            access, conversation, question, answer, citations, metrics
        )
        yield ChatEvent(
            "done",
            {
                "conversation_id": str(conversation_id),
                "message_id": str(message_id),
                "text": answer.text,
                "refused": answer.refused,
                "citations": citations,
                "metrics": metrics,
            },
        )

    async def _history(
        self, access: KnowledgeBaseAccess, conversation: Conversation | None
    ) -> tuple[list[ChatMessage], set[str]]:
        if conversation is None:
            return [], set()
        limit = 2 * self._settings.max_history_turns
        async with self._sessions() as session:
            rows = list(
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation.id)
                    .order_by(Message.created_at.desc())
                    .limit(limit)
                )
            )
            hidden = await hidden_answers(session, access, rows)
        messages = [
            ChatMessage("user" if row.role == "user" else "assistant", row.content)
            for row in reversed(rows)
            if row.id not in hidden
        ]
        sources = {
            document_id
            for row in rows
            if row.id not in hidden and row.role == "assistant" and not row.refused
            for document_id in row.metrics.get("source_document_ids", [])
        }
        return trim_history(messages, self._settings.max_history_turns), sources

    async def _rewrite(
        self, question: str, history: list[ChatMessage], spec: ModelSpec
    ) -> tuple[str, Usage]:
        try:
            return await self._answers.rewrite_query(question, history, spec)
        except ProviderError as exc:
            # Searching with the literal question is a usable fallback.
            log.warning("query_rewrite_failed", reason=exc.message)
            return question, Usage(0, 0)

    async def _save(
        self,
        access: KnowledgeBaseAccess,
        conversation: Conversation | None,
        question: str,
        answer: Answer,
        citations: list[dict[str, Any]],
        metrics: dict[str, Any],
    ) -> tuple[uuid.UUID, uuid.UUID]:
        async with self._sessions.begin() as session:
            if conversation is None:
                conversation = Conversation(
                    knowledge_base_id=access.knowledge_base.id,
                    user_id=access.user_id,
                    title=" ".join(question.split())[:120],
                )
                session.add(conversation)
                await session.flush()
            else:
                stored = await session.get(Conversation, conversation.id)
                if stored is None:
                    raise ConflictError("The conversation was deleted")
                stored.updated_at = utcnow()
            # Explicit times: the system clock can be too coarse to order two inserts.
            now = utcnow()
            session.add(
                Message(
                    conversation_id=conversation.id, role="user", content=question, created_at=now
                )
            )
            message = Message(
                created_at=now + timedelta(microseconds=1),
                conversation_id=conversation.id,
                role="assistant",
                content=answer.text,
                refused=answer.refused,
                citations=citations,
                metrics=metrics,
            )
            session.add(message)
            session.add(
                UsageEvent(
                    user_id=access.user_id,
                    knowledge_base_id=access.knowledge_base.id,
                    provider=metrics["provider"],
                    model=metrics["model"],
                    input_tokens=metrics["input_tokens"],
                    output_tokens=metrics["output_tokens"],
                    tokens_reported=metrics["tokens_reported"],
                    cost_usd=metrics["cost_usd"],
                    retrieval_ms=metrics["retrieval_ms"],
                    generation_ms=metrics["generation_ms"],
                    refused=answer.refused,
                )
            )
            await session.flush()
            return conversation.id, message.id
