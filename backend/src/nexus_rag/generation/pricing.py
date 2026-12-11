"""Cost estimation. Prices are USD per million tokens and change; override them per model."""

from nexus_rag.generation.types import ModelSpec, ProviderKind, Usage

# Anthropic first-party list prices, checked 2026-11-03. Cached-token discounts are ignored.
# Other vendors are not listed: an unknown price is reported as unknown, never as zero.
KNOWN_PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}


def estimate_cost(spec: ModelSpec, usage: Usage) -> float | None:
    """Return USD, 0.0 for local inference, or None when the price is unknown."""
    if spec.input_price is not None and spec.output_price is not None:
        prices = (spec.input_price, spec.output_price)
    elif spec.provider in (ProviderKind.OLLAMA, ProviderKind.EXTRACTIVE):
        return 0.0
    elif spec.model in KNOWN_PRICES:
        prices = KNOWN_PRICES[spec.model]
    else:
        return None
    return (usage.input_tokens * prices[0] + usage.output_tokens * prices[1]) / 1_000_000
