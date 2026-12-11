"""LLM provider adapters."""

from nexus_rag.config import Settings
from nexus_rag.generation.providers.anthropic_provider import AnthropicProvider
from nexus_rag.generation.providers.ollama import OllamaProvider
from nexus_rag.generation.providers.openai_compatible import OpenAICompatibleProvider
from nexus_rag.generation.types import LLMProvider, ProviderKind


def create_provider(kind: ProviderKind, settings: Settings) -> LLMProvider:
    timeout = settings.llm_timeout_seconds
    if kind is ProviderKind.OPENAI:
        return OpenAICompatibleProvider(timeout)
    if kind is ProviderKind.ANTHROPIC:
        return AnthropicProvider(timeout)
    if kind is ProviderKind.OLLAMA:
        return OllamaProvider(timeout)
    raise ValueError(f"{kind} is answered locally and has no provider adapter")
