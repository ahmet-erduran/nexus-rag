"""Checks with the real models. Run with NEXUS_TEST_MODELS=1 after `uv sync --extra ml`."""

import os

import pytest

from nexus_rag.config import Settings
from nexus_rag.embeddings.base import create_embedder
from nexus_rag.retrieval.rerank import create_reranker

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(not os.getenv("NEXUS_TEST_MODELS"), reason="NEXUS_TEST_MODELS is not set"),
]

QUESTION = "How many holidays do I get?"
PASSAGES = [
    "Employees receive 30 days of vacation per year.",
    "The pump must be descaled every six months.",
]


async def test_embedder_finds_a_paraphrase() -> None:
    settings = Settings(_env_file=None)
    embedder = create_embedder(settings)
    query = await embedder.embed_query(QUESTION)
    relevant, unrelated = [
        sum(a * b for a, b in zip(query, vector, strict=True))
        for vector in await embedder.embed_documents(PASSAGES)
    ]
    assert len(query) == await embedder.dimension()
    assert sum(value * value for value in query) == pytest.approx(1, abs=1e-3)
    assert relevant > embedder.min_similarity > unrelated


async def test_reranker_orders_passages() -> None:
    relevant, unrelated = await create_reranker(Settings(_env_file=None)).score(QUESTION, PASSAGES)
    assert 0 <= unrelated < relevant <= 1
