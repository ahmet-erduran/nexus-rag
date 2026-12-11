"""Metrics against hand-computed values, dataset validity and the evaluation runner."""

import asyncio
import math
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from nexus_rag.config import Settings
from nexus_rag.embeddings.base import HashingEmbedder
from nexus_rag.evaluation.answer_eval import contains_expected
from nexus_rag.evaluation.dataset import (
    EvalQuestion,
    Evidence,
    covered_evidence,
    load_dataset,
    words,
)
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
from nexus_rag.evaluation.report import render_markdown
from nexus_rag.evaluation.runner import run_evaluation
from nexus_rag.generation.providers import create_provider
from nexus_rag.generation.service import AnswerService
from nexus_rag.generation.types import ModelSpec, ProviderKind
from nexus_rag.ingestion.parsers import parse_document
from nexus_rag.ingestion.validation import EXTENSIONS
from nexus_rag.retrieval.rerank import OverlapReranker
from nexus_rag.retrieval.store import create_qdrant_client, create_vector_store

DATASET = Path(__file__).parents[3] / "eval" / "dataset"
NONE: frozenset[int] = frozenset()


class TestMetrics:
    # Ranks: 1 irrelevant, 2 contains item 0, 3 irrelevant, 4 contains items 0 and 1.
    COVERAGE = (NONE, frozenset({0}), NONE, frozenset({0, 1}))

    def test_recall_counts_each_evidence_item_once(self) -> None:
        assert [recall_at_k(self.COVERAGE, 2, k) for k in (1, 2, 4)] == [0, 0.5, 1]

    def test_precision_divides_by_k(self) -> None:
        assert precision_at_k(self.COVERAGE, 4) == 0.5
        assert precision_at_k(self.COVERAGE, 10) == 0.2

    def test_reciprocal_rank(self) -> None:
        assert reciprocal_rank(self.COVERAGE, 10) == 0.5
        assert reciprocal_rank(self.COVERAGE, 1) == 0

    def test_ndcg(self) -> None:
        gain = 1 / math.log2(3) + 1 / math.log2(5)
        ideal = 1 + 1 / math.log2(3)
        assert ndcg_at_k(self.COVERAGE, 2, 10) == pytest.approx(gain / ideal)
        assert ndcg_at_k((frozenset({0}),), 1, 10) == 1
        assert ndcg_at_k((NONE,), 0, 10) == 0

    def test_percentile_interpolates(self) -> None:
        assert percentile([4, 1, 3, 2], 0.5) == 2.5
        assert percentile([], 0.5) == 0

    def test_bootstrap_is_deterministic_and_contains_the_mean(self) -> None:
        values = [0.0, 1.0] * 20
        low, high = bootstrap_interval(values)
        assert (low, high) == bootstrap_interval(values)
        assert 0.3 < low < 0.5 < high < 0.7

    def test_threshold_selection(self) -> None:
        assert best_threshold([0.8, 0.9], [0.1, 0.4]) == pytest.approx(0.6)
        assert balanced_accuracy([0.8, 0.2], [0.1], 0.5) == 0.75


class TestDataset:
    def test_every_quote_is_in_its_document(self) -> None:
        dataset = load_dataset(DATASET)
        text = {}
        for document in dataset.documents:
            file_type = EXTENSIONS[PurePosixPath(document.filename).suffix]
            parsed = parse_document(document.data, file_type, Settings(_env_file=None))
            text[document.filename] = words(" ".join(s.text for s in parsed.segments))
        missing = [
            (question.id, evidence.quote)
            for question in dataset.questions
            for evidence in question.evidence
            if words(evidence.quote) not in text[evidence.document]
        ]
        assert missing == []

    def test_both_splits_cover_every_category(self) -> None:
        questions = load_dataset(DATASET).questions
        for split in ("dev", "test"):
            assert {q.category for q in questions if q.split == split} == {
                "lexical",
                "semantic",
                "distractor",
                "multi",
                "unanswerable",
            }

    def test_generated_files_are_current(self) -> None:
        script = DATASET.parent / "generate_dataset.py"
        result = subprocess.run(
            [sys.executable, str(script), "--check"], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stderr

    def test_evidence_is_bound_to_the_right_document(self) -> None:
        question = EvalQuestion(
            id="x",
            question="?",
            category="distractor",
            split="dev",
            evidence=[Evidence(document="a.md", quote="26 Days!")],
        )
        assert covered_evidence(question, "a.md", words("get 26 days off")) == {0}
        assert covered_evidence(question, "b.md", words("get 26 days off")) == NONE
        # Whole words only.
        assert covered_evidence(question, "a.md", words("126 days")) == NONE

    def test_unlabelled_answerable_question_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="evidence"):
            EvalQuestion(id="x", question="?", category="lexical", split="dev")


async def test_full_run_is_reproducible(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path, qdrant_url=":memory:")
    client = create_qdrant_client(settings)
    store = create_vector_store(client, settings)
    dataset = load_dataset(DATASET)

    async def run() -> dict[str, Any]:
        return await run_evaluation(
            dataset,
            settings,
            store,
            HashingEmbedder(),
            OverlapReranker(),
            strategies=["dense", "bm25", "hybrid"],
            answers=AnswerService(lambda kind: create_provider(kind, settings)),
            answer_spec=ModelSpec(provider=ProviderKind.EXTRACTIVE, model="extractive"),
        )

    first, second = await run(), await run()
    for name, report in first["strategies"].items():
        assert report["metrics"] == second["strategies"][name]["metrics"]
        assert 0 < report["metrics"]["recall@5"]["mean"] <= 1
    assert first["dataset"]["questions_without_whole_evidence"] == []
    assert "versus_baseline" in first["strategies"]["bm25"]
    assert "bm25" in render_markdown(first)
    # The temporary collections are gone.
    assert (await client.get_collections()).collections == []
    await client.close()


def test_expected_matches_do_not_count_numeric_substrings() -> None:
    assert contains_expected("The value is 1,500 EUR.", ["1500"])
    assert not contains_expected("The value is 180 EUR.", ["18"])


@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
async def test_index_failure_cleans_only_evaluation_collection(
    monkeypatch: pytest.MonkeyPatch, failure: type[BaseException]
) -> None:
    settings = Settings(_env_file=None, qdrant_url=":memory:")
    client = create_qdrant_client(settings)
    production = create_vector_store(client, settings)
    evaluation = create_vector_store(client, settings, evaluation=True)
    from uuid import uuid4

    run_id = uuid4()
    await production.ensure_collection(run_id, 384)

    async def fail(*args: object) -> None:
        assert await client.collection_exists(evaluation.collection_name(run_id))
        raise failure()

    monkeypatch.setattr(evaluation, "upsert", fail)
    try:
        with pytest.raises(failure):
            await run_evaluation(
                load_dataset(DATASET),
                settings,
                evaluation,
                HashingEmbedder(),
                OverlapReranker(),
                collection_id=run_id,
            )
        assert await client.collection_exists(production.collection_name(run_id))
        assert not await client.collection_exists(evaluation.collection_name(run_id))
    finally:
        await client.close()
