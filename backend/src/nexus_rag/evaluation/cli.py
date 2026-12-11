"""Command line entry point: ``nexus-eval``."""

import argparse
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from nexus_rag.config import Settings
from nexus_rag.embeddings.base import create_embedder
from nexus_rag.evaluation.dataset import load_dataset
from nexus_rag.evaluation.report import render_markdown
from nexus_rag.evaluation.retrieval_eval import STRATEGIES
from nexus_rag.evaluation.runner import run_evaluation
from nexus_rag.generation.providers import create_provider
from nexus_rag.generation.service import AnswerService
from nexus_rag.generation.types import ModelSpec, ProviderKind
from nexus_rag.ingestion.chunking import ChunkingConfig, ChunkStrategy
from nexus_rag.logging import configure_logging
from nexus_rag.retrieval.pipeline import RetrievalConfig
from nexus_rag.retrieval.rerank import create_reranker
from nexus_rag.retrieval.store import create_qdrant_client, create_vector_store


def _spec(provider: str | None, model: str | None, base_url: str | None) -> ModelSpec | None:
    if provider is None:
        return None
    return ModelSpec(
        provider=ProviderKind(provider),
        model=model or "extractive",
        base_url=base_url,
        # Read from the environment so that the key never appears in shell history.
        api_key=os.environ.get("NEXUS_EVAL_API_KEY"),
        temperature=0.0 if provider in ("openai", "ollama") else None,
    )


def _override(text: str) -> tuple[str, Any]:
    key, separator, value = text.partition("=")
    if key not in RetrievalConfig.model_fields or not separator:
        raise argparse.ArgumentTypeError(f"expected name=value with a retrieval option: {text}")
    return key, value


async def _run(args: argparse.Namespace) -> dict[str, Any]:
    settings = Settings()
    settings.qdrant_url = args.qdrant_url or ":memory:"
    client = create_qdrant_client(settings)
    try:
        store = create_vector_store(client, settings, evaluation=True)
        if args.cleanup_evaluation:
            await store.drop_collection(args.cleanup_evaluation)
            return {}
        dataset = load_dataset(args.dataset or settings.eval_dataset_dir)
        collection_id = uuid.uuid4()
        if settings.qdrant_url != ":memory:":
            print(f"Evaluation collection: {store.collection_name(collection_id)}", file=sys.stderr)
        return await run_evaluation(
            dataset,
            settings,
            store,
            create_embedder(settings),
            create_reranker(settings),
            strategies=args.strategies,
            chunking=ChunkingConfig(
                strategy=ChunkStrategy(args.chunk_strategy),
                chunk_size=args.chunk_size,
                chunk_overlap=args.chunk_overlap,
            ),
            retrieval=dict(args.set or []),
            answers=AnswerService(lambda kind: create_provider(kind, settings)),
            answer_spec=_spec(args.provider, args.model, args.base_url),
            judge_spec=_spec(args.judge_provider, args.judge_model, args.base_url),
            collection_id=collection_id,
        )
    finally:
        await client.close()


def main() -> None:
    defaults = ChunkingConfig()
    parser = argparse.ArgumentParser(description="Evaluate retrieval and answer quality.")
    parser.add_argument("--dataset", type=Path, help="dataset directory")
    parser.add_argument("--qdrant-url", help="evaluation-only Qdrant URL; defaults to in-memory")
    parser.add_argument(
        "--cleanup-evaluation",
        type=uuid.UUID,
        metavar="UUID",
        help="drop one interrupted evaluation collection on --qdrant-url",
    )
    parser.add_argument("--strategies", nargs="+", choices=list(STRATEGIES))
    parser.add_argument(
        "--chunk-strategy", choices=[s.value for s in ChunkStrategy], default=defaults.strategy
    )
    parser.add_argument("--chunk-size", type=int, default=defaults.chunk_size)
    parser.add_argument("--chunk-overlap", type=int, default=defaults.chunk_overlap)
    parser.add_argument(
        "--set",
        action="append",
        type=_override,
        metavar="NAME=VALUE",
        help="override a retrieval option, for example candidate_k=15",
    )
    parser.add_argument("--provider", choices=[p.value for p in ProviderKind])
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument("--judge-provider", choices=["openai", "anthropic", "ollama"])
    parser.add_argument("--judge-model")
    parser.add_argument("--output", type=Path, help="write the full JSON report here")
    args = parser.parse_args()
    if args.cleanup_evaluation and not args.qdrant_url:
        parser.error("--cleanup-evaluation requires --qdrant-url")
    # The report goes to stdout and is usually redirected to a file.
    configure_logging("WARNING", json_output=False, stream=sys.stderr)
    report = asyncio.run(_run(args))
    if args.cleanup_evaluation:
        return
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(render_markdown(report))


if __name__ == "__main__":
    main()
