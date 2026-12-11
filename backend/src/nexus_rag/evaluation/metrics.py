"""Ranking metrics and bootstrap intervals. Pure functions, no I/O."""

import math
import random
from collections.abc import Sequence
from itertools import pairwise
from statistics import fmean

# For each retrieved passage, in rank order: which evidence items it contains.
Coverage = Sequence[frozenset[int]]


def recall_at_k(coverage: Coverage, evidence_count: int, k: int) -> float:
    """Share of evidence items found in the top k.

    Measured over evidence rather than passages, so the value does not depend on how the
    documents were chunked.
    """
    found = frozenset[int]().union(*coverage[:k])
    return len(found) / evidence_count


def precision_at_k(coverage: Coverage, k: int) -> float:
    """Share of the top k that is relevant. The divisor is k even if fewer were returned."""
    return sum(1 for covered in coverage[:k] if covered) / k


def reciprocal_rank(coverage: Coverage, k: int) -> float:
    for rank, covered in enumerate(coverage[:k], start=1):
        if covered:
            return 1 / rank
    return 0.0


def ndcg_at_k(coverage: Coverage, relevant_total: int, k: int) -> float:
    """Binary-gain nDCG. ``relevant_total`` counts relevant passages in the whole index."""
    if relevant_total == 0:
        return 0.0
    gain = sum(
        1 / math.log2(rank + 1) for rank, covered in enumerate(coverage[:k], start=1) if covered
    )
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, relevant_total) + 1))
    return gain / ideal


def percentile(values: Sequence[float], fraction: float) -> float:
    """Linear-interpolated percentile."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap_interval(
    values: Sequence[float], *, samples: int = 2000, seed: int = 7
) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean, resampling questions.

    Applied to per-question differences it gives a paired comparison of two strategies.
    """
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)  # noqa: S311 - statistics, not security
    size = len(values)
    means = [fmean(rng.choices(values, k=size)) for _ in range(samples)]
    return percentile(means, 0.025), percentile(means, 0.975)


def balanced_accuracy(
    positives: Sequence[float], negatives: Sequence[float], threshold: float
) -> float:
    """Mean of the share of positives at or above, and negatives below, the threshold."""
    accepted = sum(1 for score in positives if score >= threshold) / len(positives)
    rejected = sum(1 for score in negatives if score < threshold) / len(negatives)
    return (accepted + rejected) / 2


def best_threshold(positives: Sequence[float], negatives: Sequence[float]) -> float:
    """Threshold with the highest balanced accuracy, centred between observed scores."""
    scores = sorted({*positives, *negatives})
    candidates = [scores[0], *((a + b) / 2 for a, b in pairwise(scores))]
    return max(candidates, key=lambda t: balanced_accuracy(positives, negatives, t))
