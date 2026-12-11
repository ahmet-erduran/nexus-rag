"""The retrieval pipeline: dense and BM25 search, fusion, reranking, with a full trace."""

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import BaseModel, Field

from nexus_rag.embeddings.base import Embedder
from nexus_rag.retrieval.bm25 import SparseEncoding, encode_query
from nexus_rag.retrieval.fusion import reciprocal_rank_fusion
from nexus_rag.retrieval.rerank import Reranker, term_coverage
from nexus_rag.retrieval.store import AccessScope, ScoredId, VectorStore


class RetrievalMode(StrEnum):
    DENSE = "dense"
    BM25 = "bm25"
    HYBRID = "hybrid"


class RetrievalConfig(BaseModel):
    mode: RetrievalMode = RetrievalMode.HYBRID
    rerank: bool = True
    top_k: int = Field(default=6, ge=1, le=50)
    candidate_k: int = Field(default=30, ge=1, le=200)
    rrf_k: int = Field(default=60, ge=1, le=1000)
    dense_weight: float = Field(default=1.0, ge=0, le=10)
    bm25_weight: float = Field(default=1.0, ge=0, le=10)
    # Evidence gate: a question is refused without a model call when even the best passage is
    # off topic. It is deliberately lenient, see _assess. Cosine similarity is used when dense
    # search ran, otherwise the share of query terms found.
    # None selects the threshold that belongs to the embedding model.
    min_dense_score: float | None = Field(default=None, ge=-1, le=1)
    min_term_coverage: float = Field(default=0.1, ge=0, le=1)
    # Upper bound on the passages placed in the prompt, in approximate tokens.
    context_token_budget: int = Field(default=2500, ge=200, le=100_000)


@dataclass(slots=True)
class ChunkRecord:
    """A passage loaded from the source of truth, with its document metadata."""

    id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    ordinal: int
    text: str
    section: str | None
    token_count: int
    page_start: int | None = None
    page_end: int | None = None
    row_start: int | None = None
    row_end: int | None = None
    injection_flags: list[str] = field(default_factory=list)

    @property
    def index_text(self) -> str:
        return f"{self.section}\n{self.text}" if self.section else self.text


# Returns only the passages that still exist and that the caller may read.
ChunkLoader = Callable[[list[uuid.UUID]], Awaitable[dict[uuid.UUID, ChunkRecord]]]
KeywordSearch = Callable[[SparseEncoding, int], Awaitable[list[ScoredId]]]


@dataclass(slots=True)
class RetrievedChunk:
    chunk: ChunkRecord
    rank: int
    scores: dict[str, float]


@dataclass(slots=True)
class StageTrace:
    name: str
    duration_ms: float
    results: list[ScoredId]


@dataclass(slots=True)
class EvidenceAssessment:
    signal: str
    score: float
    threshold: float

    @property
    def sufficient(self) -> bool:
        return self.score >= self.threshold


@dataclass(slots=True)
class RetrievalResult:
    hits: list[RetrievedChunk]
    stages: list[StageTrace]
    evidence: EvidenceAssessment
    total_ms: float
    # Candidates the index returned but the source of truth rejected (stale or no access).
    dropped: int


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder, reranker: Reranker) -> None:
        self._store = store
        self._embedder = embedder
        self._reranker = reranker

    async def retrieve(
        self,
        knowledge_base_id: uuid.UUID,
        query: str,
        config: RetrievalConfig,
        scope: AccessScope,
        load_chunks: ChunkLoader,
        *,
        keyword_search: KeywordSearch | None = None,
    ) -> RetrievalResult:
        started = time.perf_counter()
        depth = max(config.candidate_k, config.top_k)
        searches = []
        if config.mode in (RetrievalMode.DENSE, RetrievalMode.HYBRID):
            searches.append(self._dense(knowledge_base_id, query, scope, depth))
        if config.mode in (RetrievalMode.BM25, RetrievalMode.HYBRID):
            searches.append(self._bm25(knowledge_base_id, query, scope, depth, keyword_search))
        stages = list(await asyncio.gather(*searches))

        # The index can lag behind the database, so PostgreSQL decides what is visible.
        # This also enforces access control a second time, independently of the filter.
        stage_started = time.perf_counter()
        found = list(dict.fromkeys(hit.id for stage in stages for hit in stage.results))
        records = await load_chunks(found)
        for stage in stages:
            stage.results = [hit for hit in stage.results if hit.id in records]
        load_ms = _elapsed_ms(stage_started)

        scores: dict[uuid.UUID, dict[str, float]] = {chunk_id: {} for chunk_id in records}
        for stage in stages:
            for hit in stage.results:
                scores[hit.id][stage.name] = hit.score

        ranked = stages[0].results
        if config.mode is RetrievalMode.HYBRID:
            stage_started = time.perf_counter()
            fused = reciprocal_rank_fusion(
                [[hit.id for hit in stage.results] for stage in stages],
                k=config.rrf_k,
                weights=[config.dense_weight, config.bm25_weight],
            )
            ranked = [ScoredId(chunk_id, score) for chunk_id, score in fused]
            stages.append(StageTrace("rrf", _elapsed_ms(stage_started), ranked))
            for hit in ranked:
                scores[hit.id]["rrf"] = hit.score

        if config.rerank and ranked:
            stage_started = time.perf_counter()
            candidates = ranked[:depth]
            values = await self._reranker.score(
                query, [records[hit.id].index_text for hit in candidates]
            )
            pairs = zip(candidates, values, strict=True)
            ranked = [ScoredId(hit.id, value) for hit, value in sorted(pairs, key=lambda p: -p[1])]
            stages.append(StageTrace("rerank", _elapsed_ms(stage_started), ranked))
            for hit in ranked:
                scores[hit.id]["rerank"] = hit.score

        stages.append(StageTrace("load", load_ms, []))
        hits = [
            RetrievedChunk(records[hit.id], rank, scores[hit.id])
            for rank, hit in enumerate(ranked[: config.top_k], start=1)
        ]
        return RetrievalResult(
            hits=hits,
            stages=stages,
            evidence=self._assess(query, hits, stages, config),
            total_ms=_elapsed_ms(started),
            dropped=len(found) - len(records),
        )

    async def _dense(
        self, kb_id: uuid.UUID, query: str, scope: AccessScope, limit: int
    ) -> StageTrace:
        started = time.perf_counter()
        vector = await self._embedder.embed_query(query)
        results = await self._store.search(kb_id, vector, scope, limit)
        return StageTrace("dense", _elapsed_ms(started), results)

    async def _bm25(
        self,
        kb_id: uuid.UUID,
        query: str,
        scope: AccessScope,
        limit: int,
        keyword_search: KeywordSearch | None,
    ) -> StageTrace:
        started = time.perf_counter()
        terms = encode_query(query)
        results = (
            await keyword_search(terms, limit)
            if keyword_search is not None
            else await self._store.search(kb_id, terms, scope, limit)
        )
        return StageTrace("bm25", _elapsed_ms(started), results)

    def _assess(
        self,
        query: str,
        hits: list[RetrievedChunk],
        stages: list[StageTrace],
        config: RetrievalConfig,
    ) -> EvidenceAssessment:
        """Estimate whether the knowledge base covers the topic of the question at all.

        Scores can detect off-topic questions, but not questions whose answer is missing from an
        otherwise fitting document: BENCHMARKS.md shows that those score as high as answerable
        ones. The language model has to refuse them. Reranker scores are not used because the
        cross-encoder orders passages well but gives many correct paraphrases a score near zero.
        RRF and BM25 scores are not comparable across queries.
        """
        if config.mode is not RetrievalMode.BM25:
            signal, threshold = "dense", config.min_dense_score
            if threshold is None:
                threshold = self._embedder.min_similarity
            dense = next(stage for stage in stages if stage.name == "dense")
            score = max((hit.score for hit in dense.results), default=-1.0)
        else:
            signal, threshold = "term_coverage", config.min_term_coverage
            score = max((term_coverage(query, hit.chunk.index_text) for hit in hits), default=0.0)
        return EvidenceAssessment(signal, score, threshold if hits else max(threshold, 1e-9))
