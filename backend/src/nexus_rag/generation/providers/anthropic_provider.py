"""Anthropic Messages API through the official SDK."""

from collections.abc import AsyncIterator
from typing import Any

import anthropic

from nexus_rag.errors import ProviderError
from nexus_rag.generation.types import ChatMessage, ModelSpec, ProviderEvent, TextDelta, Usage
from nexus_rag.logging import get_logger

log = get_logger(__name__)
# Current Claude models think before answering and that counts towards max_tokens.
THINKING_ALLOWANCE = 4096


class AnthropicProvider:
    def __init__(self, timeout: float) -> None:
        self._timeout = timeout

    async def stream(
        self, system: str, messages: list[ChatMessage], spec: ModelSpec
    ) -> AsyncIterator[ProviderEvent]:
        payload: list[Any] = [{"role": m.role, "content": m.content} for m in messages]
        # `temperature` is intentionally not sent: the API rejects sampling parameters.
        try:
            async with (
                anthropic.AsyncAnthropic(
                    api_key=spec.api_key,
                    base_url=spec.base_url or "https://api.anthropic.com",
                    timeout=self._timeout,
                    max_retries=1,
                    # A redirect could lead past the address check.
                    http_client=anthropic.DefaultAsyncHttpxClient(follow_redirects=False),
                ) as client,
                client.messages.stream(
                    model=spec.model,
                    max_tokens=spec.max_output_tokens + THINKING_ALLOWANCE,
                    system=system,
                    messages=payload,
                ) as stream,
            ):
                async for text in stream.text_stream:
                    yield TextDelta(text)
                final = await stream.get_final_message()
                usage = final.usage
                yield Usage(
                    usage.input_tokens
                    + (usage.cache_read_input_tokens or 0)
                    + (usage.cache_creation_input_tokens or 0),
                    usage.output_tokens,
                )
                if final.stop_reason == "refusal":
                    raise ProviderError("The model declined to answer this request")
        except anthropic.AuthenticationError as exc:
            raise ProviderError("The provider rejected the API key") from exc
        except anthropic.NotFoundError as exc:
            raise ProviderError(f"The provider does not know the model '{spec.model}'") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError("The provider is rate limiting requests. Try again later") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError("The provider could not be reached") from exc
        except anthropic.APIError as exc:
            log.warning("provider_error", provider="anthropic", error=str(exc)[:500])
            raise ProviderError("The provider returned an error") from exc
