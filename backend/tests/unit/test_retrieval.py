"""BM25 encoding, fusion, the vector store and the retrieval pipeline."""

import math
import uuid
from collections import Counter

import httpx
import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException

from nexus_rag.embeddings.base import HashingEmbedder
from nexus_rag.embeddings.cache import load_cached_first
from nexus_rag.retrieval import bm25
from nexus_rag.retrieval.fusion import reciprocal_rank_fusion
from nexus_rag.retrieval.pipeline import ChunkRecord, RetrievalConfig, Retriever
from nexus_rag.retrieval.rerank import OverlapReranker
from nexus_rag.retrieval.store import AccessScope, VectorPoint, VectorStore
from nexus_rag.retrieval.text import analyze

KB = uuid.UUID(int=1)
OWNER = AccessScope(uuid.UUID(int=100), sees_restricted=True)
TEXTS = [
    "The battery of the AQ-200 lasts ten days.",
    "Error E-4102 means that the pump is blocked.",
    "Employees receive twenty five vacation days per year.",
    "The pump must be cleaned every month. Clean the pump filter too.",
    "Vacation requests are approved by the team lead.",
]


def record(index: int, text: str) -> ChunkRecord:
    return ChunkRecord(
        id=uuid.UUID(int=index + 1),
        document_id=uuid.UUID(int=index + 1000),
        filename=f"{index}.txt",
        ordinal=0,
        text=text,
        section=None,
        token_count=10,
    )


class Corpus:
    def __init__(self, texts: list[str]) -> None:
        self.records = {r.id: r for r in (record(i, t) for i, t in enumerate(texts))}
        self.store = VectorStore(AsyncQdrantClient(location=":memory:"), payload_indexes=False)
        self.embedder = HashingEmbedder()
        self.hidden: set[uuid.UUID] = set()

    async def index(self, restricted: dict[int, uuid.UUID] | None = None) -> None:
        restricted = restricted or {}
        await self.store.ensure_collection(KB, 384)
        points = []
        for index, item in enumerate(self.records.values()):
            [dense] = await self.embedder.embed_documents([item.text])
            uploader = restricted.get(index)
            points.append(
                VectorPoint(
                    item.id, item.document_id, 1, uploader is not None, uploader, dense,
                    bm25.encode_document(item.text),
                )
            )  # fmt: skip
        await self.store.upsert(KB, points)

    async def load(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, ChunkRecord]:
        return {i: self.records[i] for i in ids if i in self.records and i not in self.hidden}

    @property
    def retriever(self) -> Retriever:
        return Retriever(self.store, self.embedder, OverlapReranker())


@pytest.fixture
async def corpus() -> Corpus:
    corpus = Corpus(TEXTS)
    await corpus.index()
    return corpus


def test_analyzer_stems_drops_stopwords_and_keeps_identifiers() -> None:
    assert analyze("The pumps were Cleaned") == analyze("pump cleaning")
    assert analyze("the of and") == []
    assert analyze("E-4102") == ["e-4102", "e", "4102"]


async def test_sparse_scores_equal_reference_bm25(corpus: Corpus) -> None:
    """Qdrant's dot product with server-side IDF must equal the textbook formula."""
    query = "clean the pump"
    documents = {r.id: analyze(r.text) for r in corpus.records.values()}

    def reference(terms: list[str]) -> float:
        counts, score = Counter(terms), 0.0
        for term in set(analyze(query)):
            containing = sum(1 for d in documents.values() if term in d)
            idf = math.log((len(documents) - containing + 0.5) / (containing + 0.5) + 1)
            length = 1 - bm25.B + bm25.B * len(terms) / bm25.AVERAGE_LENGTH
            score += idf * counts[term] * (bm25.K1 + 1) / (counts[term] + bm25.K1 * length)
        return score

    results = await corpus.store.search(KB, bm25.encode_query(query), OWNER, 5)
    assert results[0].id == uuid.UUID(int=4)
    for hit in results:
        assert hit.score == pytest.approx(reference(documents[hit.id]), rel=1e-3)


def test_rrf_matches_hand_computation() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60))
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["c"] == pytest.approx(1 / 62)


def test_rrf_weights_and_stable_ties() -> None:
    ranked = reciprocal_rank_fusion([["a"], ["b"]], weights=[1, 2])
    assert [item for item, _ in ranked] == ["b", "a"]
    assert [item for item, _ in reciprocal_rank_fusion([["a"], ["b"]])] == ["a", "b"]
    with pytest.raises(ValueError, match="weight"):
        reciprocal_rank_fusion([["a"]], weights=[1, 2])


@pytest.mark.parametrize(
    ("mode", "rerank", "stages"),
    [
        ("dense", False, {"dense"}),
        ("bm25", False, {"bm25"}),
        ("hybrid", False, {"dense", "bm25", "rrf"}),
        ("hybrid", True, {"dense", "bm25", "rrf", "rerank"}),
    ],
)
async def test_modes_expose_their_stages(
    corpus: Corpus, mode: str, rerank: bool, stages: set[str]
) -> None:
    config = RetrievalConfig(mode=mode, rerank=rerank, top_k=2)
    result = await corpus.retriever.retrieve(KB, "error E-4102", config, OWNER, corpus.load)
    assert {s.name for s in result.stages} == stages | {"load"}
    assert result.hits[0].chunk.text == TEXTS[1]
    assert len(result.hits) <= 2
    assert [hit.rank for hit in result.hits] == list(range(1, len(result.hits) + 1))


async def test_source_of_truth_overrides_the_index(corpus: Corpus) -> None:
    corpus.hidden = {uuid.UUID(int=2)}
    result = await corpus.retriever.retrieve(
        KB, "error E-4102", RetrievalConfig(), OWNER, corpus.load
    )
    assert TEXTS[1] not in [hit.chunk.text for hit in result.hits]
    assert result.dropped == 1
    assert all(hit.id != uuid.UUID(int=2) for stage in result.stages for hit in stage.results)


async def test_index_filter_hides_restricted_points() -> None:
    uploader = uuid.UUID(int=200)
    corpus = Corpus(TEXTS)
    await corpus.index(restricted={1: uploader})
    query = await corpus.embedder.embed_query("E-4102")

    async def visible(scope: AccessScope) -> bool:
        hits = await corpus.store.search(KB, query, scope, 5)
        return uuid.UUID(int=2) in {hit.id for hit in hits}

    assert await visible(OWNER)
    assert await visible(AccessScope(uploader, sees_restricted=False))
    assert not await visible(AccessScope(uuid.UUID(int=300), sees_restricted=False))
    with pytest.raises(ValueError, match="visibility-scoped"):
        await corpus.store.search(KB, bm25.encode_query("E-4102"), AccessScope(uploader, False), 5)


async def test_evidence_gate_rejects_only_off_topic_questions(corpus: Corpus) -> None:
    async def assess(query: str, **options: object) -> tuple[str, bool]:
        config = RetrievalConfig.model_validate(options)
        result = await corpus.retriever.retrieve(KB, query, config, OWNER, corpus.load)
        return result.evidence.signal, result.evidence.sufficient

    off_topic = "quantum entanglement theorem"
    for rerank in (True, False):
        assert await assess("vacation days", rerank=rerank) == ("dense", True)
        assert await assess(off_topic, rerank=rerank) == ("dense", False)
        assert await assess("vacation days", mode="bm25", rerank=rerank) == ("term_coverage", True)
        assert await assess(off_topic, mode="bm25", rerank=rerank) == ("term_coverage", False)
    assert await assess("vacation days", min_dense_score=1) == ("dense", False)


async def test_missing_collection_and_empty_query_terms() -> None:
    corpus = Corpus([])
    config = RetrievalConfig(min_dense_score=-1)
    result = await corpus.retriever.retrieve(KB, "the of", config, OWNER, corpus.load)
    assert result.hits == []
    assert not result.evidence.sufficient


def test_models_are_downloaded_only_when_missing_from_the_cache() -> None:
    attempts: list[bool] = []

    def load(local_files_only: bool, cached: bool) -> str:
        attempts.append(local_files_only)
        if local_files_only and not cached:
            raise OSError("not in the cache")
        return "model"

    assert load_cached_first(lambda local: load(local, cached=True), "m") == "model"
    assert attempts == [True]
    attempts.clear()
    assert load_cached_first(lambda local: load(local, cached=False), "m") == "model"
    assert attempts == [True, False]


async def test_search_retries_a_failed_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    client = AsyncQdrantClient(":memory:")
    outcomes: list[Exception | bool] = [
        ResponseHandlingException(httpx.ConnectError("name resolution")),
        False,
    ]

    async def collection_exists(_: str) -> bool:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(client, "collection_exists", collection_exists)
    scope = AccessScope(uuid.uuid4(), sees_restricted=True)
    assert await VectorStore(client).search(uuid.uuid4(), [0.0], scope, 1) == []
    assert outcomes == []
    await client.close()


async def test_vector_cleanup_preserves_later_staged_version(corpus: Corpus) -> None:
    document = uuid.UUID(int=1000)
    [dense] = await corpus.embedder.embed_documents([TEXTS[0]])
    sparse = bm25.encode_document(TEXTS[0])
    live = VectorPoint(uuid.UUID(int=50), document, 2, False, None, dense, sparse)
    staged = VectorPoint(uuid.UUID(int=51), document, 3, False, None, dense, sparse)
    await corpus.store.upsert(KB, [live, staged])
    await corpus.store.delete_document(KB, document, before_version=2)
    hits = await corpus.store.search(KB, bm25.encode_query("battery"), OWNER, 5)
    assert {hit.id for hit in hits} == {live.id, staged.id}
    await corpus.store.delete_document(KB, document, only_version=2)
    hits = await corpus.store.search(KB, bm25.encode_query("battery"), OWNER, 5)
    assert [hit.id for hit in hits] == [staged.id]
