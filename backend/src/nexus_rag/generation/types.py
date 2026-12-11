"""Types shared by the generation layer."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, Protocol


class ProviderKind(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"
    # Quotes the best passages verbatim. Works with no model and no credentials.
    EXTRACTIVE = "extractive"


@dataclass(slots=True, frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(slots=True, frozen=True, repr=False)
class ModelSpec:
    """Everything needed to call a model. ``api_key`` is decrypted just before the call."""

    provider: ProviderKind
    model: str
    base_url: str | None = None
    api_key: str | None = None
    temperature: float | None = None
    max_output_tokens: int = 1024
    input_price: float | None = None
    output_price: float | None = None

    def __repr__(self) -> str:  # keeps the key out of logs and tracebacks
        return f"ModelSpec(provider={self.provider.value}, model={self.model!r})"


@dataclass(slots=True, frozen=True)
class TextDelta:
    text: str


@dataclass(slots=True, frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    # False when counts are local estimates rather than provider-reported.
    reported: bool = True


ProviderEvent = TextDelta | Usage


class LLMProvider(Protocol):
    def stream(
        self, system: str, messages: list[ChatMessage], spec: ModelSpec
    ) -> AsyncIterator[ProviderEvent]:
        """Yield text deltas, then at most one ``Usage``. Failures raise ProviderError."""
        ...
