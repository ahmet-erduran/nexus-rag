"""Renders evaluation reports as Markdown tables."""

from typing import Any


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _interval(metric: dict[str, Any]) -> str:
    low, high = metric["ci95"]
    return f"{metric['mean']:.3f} [{low:.3f}, {high:.3f}]"


def _signed(metric: dict[str, Any]) -> str:
    low, high = metric["ci95"]
    return f"{metric['difference']:+.3f} [{low:+.3f}, {high:+.3f}]"


def render_markdown(report: dict[str, Any]) -> str:
    env, data = report["environment"], report["dataset"]
    strategies: dict[str, Any] = report["strategies"]
    lines = [
        f"Dataset `{data['fingerprint']}`: {data['documents']} documents, {data['chunks']} chunks, "
        f"{data['questions']} questions ({data['answerable']} answerable).",
        f"Chunking: {report['chunking']}.",
        f"Models: {env['embedding_model']}, {env['reranker_model']} on {env['device']}; "
        f"Qdrant {env['qdrant']}; {env['timestamp']}.",
        "",
        "### Retrieval quality (mean, 95% bootstrap interval)",
        "",
        "| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |",
        "|---|---|---|---|---|---|",
    ]
    for name, result in strategies.items():
        m = result["metrics"]
        cells = [
            _interval(m[k]) if k in m else "n/a"
            for k in ("recall@5", "recall@10", "precision@5", "mrr@10", "ndcg@10")
        ]
        lines.append(f"| {name} | {' | '.join(cells)} |")
    if any("versus_baseline" in result for result in strategies.values()):
        lines += [
            "",
            "### Paired difference to dense retrieval",
            "",
            "| Strategy | Recall@5 | MRR@10 | nDCG@10 |",
            "|---|---|---|---|",
        ]
        for name, result in strategies.items():
            if versus := result.get("versus_baseline"):
                cells = [_signed(versus[k]) for k in ("recall@5", "mrr@10", "ndcg@10")]
                lines.append(f"| {name} | {' | '.join(cells)} |")
    categories = sorted({c for result in strategies.values() for c in result["by_category"]})
    lines += [
        "",
        "### MRR@10 by question category",
        "",
        f"| Strategy | {' | '.join(categories)} |",
        f"|---|{'---|' * len(categories)}",
    ]
    for name, result in strategies.items():
        cells = [f"{result['by_category'][c]['mrr@10']:.3f}" for c in categories]
        lines.append(f"| {name} | {' | '.join(cells)} |")
    lines += [
        "",
        "### Retrieval latency (ms)",
        "",
        "| Strategy | p50 | p95 |",
        "|---|---|---|",
        *(
            f"| {name} | {r['latency_ms']['p50']:.1f} | {r['latency_ms']['p95']:.1f} |"
            for name, r in strategies.items()
        ),
        "",
        "### Evidence gate on the test split",
        "",
        "| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused "
        "| Threshold tuned on dev | Balanced accuracy: configured / tuned |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, result in strategies.items():
        if gate := result["evidence_gate"]:
            now, tuned = gate["configured"], gate["tuned_on_dev"]
            lines.append(
                f"| {name} | {gate['signal']} | {now['threshold']:.3f} "
                f"| {_percent(now['answerable_accepted'])} "
                f"| {_percent(now['unanswerable_refused'])} | {tuned['threshold']:.3f} "
                f"| {now['balanced_accuracy']:.3f} / {tuned['balanced_accuracy']:.3f} |"
            )
    if answers := report.get("answers"):
        lines += [
            "",
            f"### Answers: {answers['provider']} / {answers['model']}",
            "",
            "| Measure | Value |",
            "|---|---|",
        ]
        for key, value in answers["summary"].items():
            shown = (
                "n/a" if value is None else f"{value:.3f}" if isinstance(value, float) else value
            )
            lines.append(f"| {key} | {shown} |")
    return "\n".join(lines) + "\n"
