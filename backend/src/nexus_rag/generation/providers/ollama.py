"""Ollama's native chat API, which reports token counts for every model."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from nexus_rag.errors import ProviderError
from nexus_rag.generation.types import ChatMessage, ModelSpec, ProviderEvent, TextDelta, Usage
from nexus_rag.logging import get_logger

log = get_logger(__name__)
DEFAULT_BASE_URL = "http://localhost:11434"


class OllamaProvider:
    def __init__(self, timeout: float, context_tokens: int = 8192) -> None:
        self._timeout = timeout
        # Ollama silently truncates prompts beyond num_ctx, and its default is small.
        self._context_tokens = context_tokens

    async def stream(
        self, system: str, messages: list[ChatMessage], spec: ModelSpec
    ) -> AsyncIterator[ProviderEvent]:
        options: dict[str, Any] = {
            "num_predict": spec.max_output_tokens,
            "num_ctx": self._context_tokens,
        }
        if spec.temperature is not None:
            options["temperature"] = spec.temperature
        payload = {
            "model": spec.model,
            "stream": True,
            "options": options,
            "messages": [
                {"role": "system", "content": system},
                *({"role": m.role, "content": m.content} for m in messages),
            ],
        }
        url = f"{(spec.base_url or DEFAULT_BASE_URL).rstrip('/')}/api/chat"
        try:
            async with (
                httpx.AsyncClient(timeout=self._timeout, follow_redirects=False) as client,
                client.stream("POST", url, json=payload) as response,
            ):
                if response.status_code == 404:
                    raise ProviderError(
                        f"Ollama does not have the model '{spec.model}'. "
                        f"Run: ollama pull {spec.model}"
                    )
                if response.status_code != 200:
                    body = (await response.aread())[:500]
                    log.warning("provider_error", provider="ollama", error=repr(body))
                    raise ProviderError("Ollama returned an error")
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if "error" in event:
                        log.warning("provider_error", provider="ollama", error=event["error"])
                        raise ProviderError("Ollama returned an error")
                    if text := event.get("message", {}).get("content"):
                        yield TextDelta(text)
                    if event.get("done"):
                        yield Usage(event.get("prompt_eval_count", 0), event.get("eval_count", 0))
        except httpx.HTTPError as exc:
            raise ProviderError("Ollama could not be reached") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("Ollama returned an unreadable response") from exc
