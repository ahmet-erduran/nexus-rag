"""Turns a question and retrieved evidence into a streamed, cited answer.

This module knows nothing about HTTP or the database, so the evaluation framework runs
exactly the code that serves users.
"""

import re
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field

from nexus_rag.generation.citations import has_content, split_claims, validate_citations
from nexus_rag.generation.context import BuiltContext, build_context
from nexus_rag.generation.extractive import extractive_answer
from nexus_rag.generation.pricing import estimate_cost
from nexus_rag.generation.prompts import (
    NO_EVIDENCE,
    REFUSAL_TEXT,
    REWRITE_PROMPT,
    SYSTEM_PROMPT,
    build_user_message,
)
from nexus_rag.generation.types import (
    ChatMessage,
    LLMProvider,
    ModelSpec,
    ProviderKind,
    TextDelta,
    Usage,
)
from nexus_rag.ingestion.tokens import count_tokens
from nexus_rag.retrieval.pipeline import RetrievalResult

ProviderFactory = Callable[[ProviderKind], LLMProvider]
HISTORY_TOKEN_BUDGET = 1500
_REFUSAL_MARKER = re.compile(rf"(?<!\w){NO_EVIDENCE}(?!\w)[\s\]\x22'*.!]*$")


@dataclass(slots=True)
class Answer:
    """The final, validated answer."""

    text: str
    refused: bool
    cited: list[int]
    invalid_citations: list[int]
    uncited_claims: int
    usage: Usage
    cost_usd: float | None
    generation_ms: float
    first_token_ms: float | None
    context_tokens: int = 0
    refusal_reason: str | None = None


@dataclass(slots=True)
class _Accumulator:
    text: list[str] = field(default_factory=list)
    usage: Usage | None = None


def trim_history(messages: list[ChatMessage], max_turns: int) -> list[ChatMessage]:
    """Keep the most recent turns within the turn limit and a token budget."""
    kept: list[ChatMessage] = []
    used = 0
    for message in reversed(messages[-2 * max_turns :] if max_turns else []):
        used += count_tokens(message.content)
        if used > HISTORY_TOKEN_BUDGET:
            break
        kept.append(message)
    kept.reverse()
    # Providers expect the first message to come from the user.
    while kept and kept[0].role != "user":
        kept.pop(0)
    return kept


class AnswerService:
    def __init__(self, providers: ProviderFactory) -> None:
        self._providers = providers

    async def rewrite_query(
        self, question: str, history: list[ChatMessage], spec: ModelSpec
    ) -> tuple[str, Usage]:
        """Make a follow-up question searchable. Needs a model, so extractive mode skips it."""
        if not history or spec.provider is ProviderKind.EXTRACTIVE:
            return question, Usage(0, 0)
        messages = [*history, ChatMessage("user", question)]
        result = _Accumulator()
        async for event in self._providers(spec.provider).stream(REWRITE_PROMPT, messages, spec):
            if isinstance(event, TextDelta):
                result.text.append(event.text)
            else:
                result.usage = event
        rewritten = " ".join("".join(result.text).split()).strip("\"'")
        usage = result.usage or Usage(0, 0, reported=False)
        # An empty or rambling result is worse than the original question.
        if not rewritten or len(rewritten) > max(400, 4 * len(question)):
            return question, usage
        return rewritten, usage

    def prepare(self, retrieval: RetrievalResult, token_budget: int) -> BuiltContext:
        """Build the context, or an empty one when the evidence gate fails."""
        hits = retrieval.hits if retrieval.evidence.sufficient else []
        return build_context(hits, token_budget)

    async def stream(
        self,
        question: str,
        context: BuiltContext,
        history: list[ChatMessage],
        spec: ModelSpec,
    ) -> AsyncIterator[str | Answer]:
        """Yield text pieces, then one ``Answer`` whose text supersedes the pieces."""
        started = time.perf_counter()
        if not context.sources:
            yield REFUSAL_TEXT
            yield _refusal(spec, Usage(0, 0), started, None, context, "insufficient_evidence")
            return
        if spec.provider is ProviderKind.EXTRACTIVE:
            text = extractive_answer(question, context.sources)
            first = _ms(started)
            yield text
            yield self._finish(text, context, spec, Usage(0, 0), started, first)
            return

        messages = [*history, ChatMessage("user", build_user_message(question, context.text))]
        pieces: list[str] = []
        held = ""  # start of the answer, withheld while it could still be the refusal marker
        released = False
        usage: Usage | None = None
        first_token: float | None = None
        async for event in self._providers(spec.provider).stream(SYSTEM_PROMPT, messages, spec):
            if isinstance(event, Usage):
                usage = event
                continue
            first_token = first_token if first_token is not None else _ms(started)
            pieces.append(event.text)
            if released:
                yield event.text
                continue
            held += event.text
            if not _could_be_marker(held):
                released = True
                yield held

        text = "".join(pieces).strip()
        if usage is None:
            prompt = SYSTEM_PROMPT + "".join(m.content for m in messages)
            usage = Usage(count_tokens(prompt), count_tokens(text), reported=False)
        # Small models decorate the marker or put it behind an explanation.
        found_nothing = _REFUSAL_MARKER.search(text) is not None
        if found_nothing or not has_content(text):
            if not released:
                yield REFUSAL_TEXT
            reason = "model_found_no_evidence" if found_nothing else "empty_response"
            yield _refusal(spec, usage, started, first_token, context, reason)
            return
        if not released:
            yield held
        yield self._finish(text, context, spec, usage, started, first_token)

    @staticmethod
    def _finish(
        text: str,
        context: BuiltContext,
        spec: ModelSpec,
        usage: Usage,
        started: float,
        first_token: float | None,
    ) -> Answer:
        check = validate_citations(text, len(context.sources))
        return Answer(
            text=check.text,
            refused=False,
            cited=check.cited,
            invalid_citations=check.invalid,
            uncited_claims=sum(1 for _, cited in split_claims(check.text) if not cited),
            usage=usage,
            cost_usd=estimate_cost(spec, usage),
            generation_ms=_ms(started),
            first_token_ms=first_token,
            context_tokens=context.token_count,
        )


def _could_be_marker(text: str) -> bool:
    text = text.lstrip(' \n[*"')
    return NO_EVIDENCE.startswith(text) or text.startswith(NO_EVIDENCE)


def _ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


def _refusal(
    spec: ModelSpec,
    usage: Usage,
    started: float,
    first_token: float | None,
    context: BuiltContext,
    reason: str,
) -> Answer:
    return Answer(
        text=REFUSAL_TEXT,
        refused=True,
        cited=[],
        invalid_citations=[],
        uncited_claims=0,
        usage=usage,
        cost_usd=estimate_cost(spec, usage),
        generation_ms=_ms(started),
        first_token_ms=first_token,
        context_tokens=context.token_count,
        refusal_reason=reason,
    )
