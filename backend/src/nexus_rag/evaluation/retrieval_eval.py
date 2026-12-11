"""Runs retrieval strategies over the dataset with the production pipeline."""

import time
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath
from statistics import fmean
from typing import Any

from nexus_rag.config import Settings
from nexus_rag.embeddings.base import Embedder
from nexus_rag.evaluation.dataset import EvalDataset, EvalQuestion, covered_evidence, words
from nexus_rag.evaluation.metrics import (
    balanced_accuracy,
    best_threshold,
    bootstrap_interval,
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from nexus_rag.ingestion.chunking import ChunkingConfig, chunk_segments
from nexus_rag.ingestion.parsers import parse_document
from nexus_rag.ingestion.validation import EXTENSIONS
from nexus_rag.retrieval.bm25 import encode_document
from nexus_rag.retrieval.pipeline import (
    ChunkRecord,
    RetrievalConfig,
    RetrievalMode,
    RetrievalResult,
    Retriever,
)
from nexus_rag.retrieval.store import AccessScope, VectorPoint, VectorStore

STRATEGIES: dict[str, dict[str, Any]] = {
    "dense": {"mode": RetrievalMode.DENSE, "rerank": False},
    "bm25": {"mode": RetrievalMode.BM25, "rerank": False},
    "hybrid": {"mode": RetrievalMode.HYBRID, "rerank": False},
    "dense+rerank": {"mode": RetrievalMode.DENSE, "rerank": True},
    "bm25+rerank": {"mode": RetrievalMode.BM25, "rerank": True},
    "hybrid+rerank": {"mode": RetrievalMode.HYBRID, "rerank": True},
}
BASELINE = "dense"
K_VALUES = (1, 3, 5, 10)
DEPTH = max(K_VALUES)
SCOPE = AccessScope(uuid.UUID(int=0), sees_restricted=True)


@dataclass(slots=True)
class IndexedCorpus:
    knowledge_base_id: uuid.UUID
    records: dict[uuid.UUID, ChunkRecord]
    passage_words: dict[uuid.UUID, str]
    build_seconds: float

    async def load(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, ChunkRecord]:
        return {chunk_id: self.records[chunk_id] for chunk_id in ids if chunk_id in self.records}

    def relevant_total(self, question: EvalQuestion) -> int:
        return sum(
            1
            for chunk_id, record in self.records.items()
            if covered_evidence(question, record.filename, self.passage_words[chunk_id])
        )


async def index_corpus(
    dataset: EvalDataset,
    chunking: ChunkingConfig,
    settings: Settings,
    store: VectorStore,
    embedder: Embedder,
    kb_id: uuid.UUID,
) -> IndexedCorpus:
    """Index the dataset into a temporary collection. The caller drops it."""
    started = time.perf_counter()
    records: dict[uuid.UUID, ChunkRecord] = {}
    for document in dataset.documents:
        document_id = uuid.uuid5(uuid.NAMESPACE_URL, document.filename)
        file_type = EXTENSIONS[PurePosixPath(document.filename).suffix]
        parsed = parse_document(document.data, file_type, settings)
        for ordinal, draft in enumerate(chunk_segments(parsed.segments, chunking)):
            record = ChunkRecord(
                id=uuid.uuid5(document_id, str(ordinal)),
                document_id=document_id,
                filename=document.filename,
                ordinal=ordinal,
                text=draft.text,
                section=draft.section,
                token_count=draft.token_count,
                page_start=draft.page_start,
                page_end=draft.page_end,
                row_start=draft.row_start,
                row_end=draft.row_end,
            )
            records[record.id] = record
    vectors = await embedder.embed_documents([record.index_text for record in records.values()])
    await store.ensure_collection(kb_id, await embedder.dimension())
    await store.upsert(
        kb_id,
        [
            VectorPoint(
                id=record.id,
                document_id=record.document_id,
                version=1,
                restricted=False,
                uploader_id=None,
                dense=vector,
                sparse=encode_document(record.index_text),
            )
            for record, vector in zip(records.values(), vectors, strict=True)
        ],
    )
    if await store.point_count(kb_id) != len(records):
        raise RuntimeError("Evaluation index is missing passages after upsert")
    return IndexedCorpus(
        kb_id,
        records,
        {chunk_id: words(record.text) for chunk_id, record in records.items()},
        time.perf_counter() - started,
    )


async def evaluate_strategies(
    dataset: EvalDataset,
    corpus: IndexedCorpus,
    retriever: Retriever,
    names: list[str],
    overrides: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate each strategy and compare it with the dense baseline."""
    per_strategy: dict[str, dict[str, Any]] = {}
    for name in names:
        config = RetrievalConfig.model_validate({**overrides, **STRATEGIES[name], "top_k": DEPTH})
        # Load models and open connections before timing anything.
        await _retrieve(retriever, corpus, "warm up", config)
        rows = []
        for question in dataset.questions:
            result = await _retrieve(retriever, corpus, question.question, config)
            rows.append(_score(question, result, corpus))
        per_strategy[name] = {
            "config": config.model_dump(mode="json"),
            "metrics": _aggregate(rows),
            "by_category": _by_category(rows),
            "latency_ms": _latency(rows),
            "evidence_gate": _gate(rows),
            "questions": rows,
        }
    if BASELINE in per_strategy:
        for name, report in per_strategy.items():
            if name != BASELINE:
                report["versus_baseline"] = _compare(
                    report["questions"], per_strategy[BASELINE]["questions"]
                )
    return per_strategy


async def _retrieve(
    retriever: Retriever, corpus: IndexedCorpus, query: str, config: RetrievalConfig
) -> RetrievalResult:
    return await retriever.retrieve(corpus.knowledge_base_id, query, config, SCOPE, corpus.load)


def _score(
    question: EvalQuestion, result: RetrievalResult, corpus: IndexedCorpus
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": question.id,
        "category": question.category,
        "split": question.split,
        "total_ms": result.total_ms,
        "stages_ms": {stage.name: stage.duration_ms for stage in result.stages},
        "evidence_signal": result.evidence.signal,
        "evidence_score": result.evidence.score,
        "evidence_threshold": result.evidence.threshold,
    }
    if question.answerable:
        coverage = [
            covered_evidence(question, hit.chunk.filename, corpus.passage_words[hit.chunk.id])
            for hit in result.hits
        ]
        total = corpus.relevant_total(question)
        row["relevant_total"] = total
        metrics = {"mrr@10": reciprocal_rank(coverage, DEPTH)}
        for k in K_VALUES:
            metrics[f"recall@{k}"] = recall_at_k(coverage, len(question.evidence), k)
            metrics[f"precision@{k}"] = precision_at_k(coverage, k)
            metrics[f"ndcg@{k}"] = ndcg_at_k(coverage, total, k)
        row["metrics"] = metrics
    return row


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [row["metrics"] for row in rows if "metrics" in row]
    if not scored:
        return {}
    summary = {}
    for name in scored[0]:
        values = [metrics[name] for metrics in scored]
        low, high = bootstrap_interval(values)
        summary[name] = {"mean": fmean(values), "ci95": [low, high]}
    return summary


def _by_category(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, float]]] = {}
    for row in rows:
        if "metrics" in row:
            groups.setdefault(row["category"], []).append(row["metrics"])
    return {
        category: {
            "questions": len(group),
            **{name: fmean(m[name] for m in group) for name in ("recall@5", "mrr@10", "ndcg@10")},
        }
        for category, group in sorted(groups.items())
    }


def _latency(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = [row["total_ms"] for row in rows]
    stages = {name for row in rows for name in row["stages_ms"]}
    return {
        "p50": percentile(totals, 0.5),
        "p95": percentile(totals, 0.95),
        "mean": fmean(totals),
        "stage_p50": {
            name: percentile([row["stages_ms"].get(name, 0.0) for row in rows], 0.5)
            for name in sorted(stages)
        },
    }


def _gate(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """How well the evidence score separates answerable from unanswerable questions.

    The threshold is chosen on the dev split and judged on the test split, so the reported
    accuracy is not inflated by tuning.
    """

    def scores(split: str, answerable: bool) -> list[float]:
        return [
            row["evidence_score"]
            for row in rows
            if row["split"] == split and (row["category"] != "unanswerable") is answerable
        ]

    dev, test = (
        (scores("dev", True), scores("dev", False)),
        (
            scores("test", True),
            scores("test", False),
        ),
    )
    if not all((*dev, *test)):
        return None
    tuned = best_threshold(*dev)
    configured = rows[0]["evidence_threshold"]

    def judge(threshold: float) -> dict[str, float]:
        positives, negatives = test
        return {
            "threshold": threshold,
            "answerable_accepted": sum(s >= threshold for s in positives) / len(positives),
            "unanswerable_refused": sum(s < threshold for s in negatives) / len(negatives),
            "balanced_accuracy": balanced_accuracy(positives, negatives, threshold),
        }

    return {
        "signal": rows[0]["evidence_signal"],
        "test_answerable": len(test[0]),
        "test_unanswerable": len(test[1]),
        "configured": judge(configured),
        "tuned_on_dev": judge(tuned),
    }


def _compare(rows: list[dict[str, Any]], baseline: list[dict[str, Any]]) -> dict[str, Any]:
    base = {row["id"]: row["metrics"] for row in baseline if "metrics" in row}
    comparison = {}
    for name in ("recall@5", "mrr@10", "ndcg@10"):
        differences = [
            row["metrics"][name] - base[row["id"]][name] for row in rows if "metrics" in row
        ]
        if not differences:
            continue
        low, high = bootstrap_interval(differences)
        comparison[name] = {"difference": fmean(differences), "ci95": [low, high]}
    return comparison
