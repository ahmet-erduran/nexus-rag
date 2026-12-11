"""OpenAI and any server implementing its chat completions API (vLLM, LM Studio, ...)."""

from collections.abc import AsyncIterator
from typing import Any

import openai

from nexus_rag.errors import ProviderError
from nexus_rag.generation.types import ChatMessage, ModelSpec, ProviderEvent, TextDelta, Usage
from nexus_rag.logging import get_logger

log = get_logger(__name__)


class OpenAICompatibleProvider:
    def __init__(self, timeout: float) -> None:
        self._timeout = timeout

    async def stream(
        self, system: str, messages: list[ChatMessage], spec: ModelSpec
    ) -> AsyncIterator[ProviderEvent]:
        options: dict[str, Any] = {}
        if spec.temperature is not None:
            options["temperature"] = spec.temperature
        # OpenAI's own API renamed max_tokens; most compatible servers only know the old name.
        limit = "max_tokens" if spec.base_url else "max_completion_tokens"
        options[limit] = spec.max_output_tokens
        payload: list[Any] = [
            {"role": "system", "content": system},
            *({"role": m.role, "content": m.content} for m in messages),
        ]
        try:
            async with openai.AsyncOpenAI(
                # Local servers often need no key, but the SDK insists on one.
                api_key=spec.api_key or "not-needed",
                base_url=spec.base_url or "https://api.openai.com/v1",
                timeout=self._timeout,
                max_retries=1,
                # A redirect could lead past the address check.
                http_client=openai.DefaultAsyncHttpxClient(follow_redirects=False),
            ) as client:
                stream = await client.chat.completions.create(
                    model=spec.model,
                    messages=payload,
                    stream=True,
                    stream_options={"include_usage": True},
                    **options,
                )
                async for chunk in stream:
                    if chunk.choices and (text := chunk.choices[0].delta.content):
                        yield TextDelta(text)
                    if chunk.usage:
                        yield Usage(chunk.usage.prompt_tokens, chunk.usage.completion_tokens)
        except openai.AuthenticationError as exc:
            raise ProviderError("The provider rejected the API key") from exc
        except openai.NotFoundError as exc:
            raise ProviderError(f"The provider does not know the model '{spec.model}'") from exc
        except openai.RateLimitError as exc:
            raise ProviderError("The provider is rate limiting requests. Try again later") from exc
        except openai.APIConnectionError as exc:
            raise ProviderError("The provider could not be reached") from exc
        except openai.APIError as exc:
            log.warning("provider_error", provider="openai", error=str(exc)[:500])
            raise ProviderError("The provider returned an error") from exc
