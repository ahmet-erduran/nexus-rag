"""BM25 as sparse vectors.

BM25 scores a document by summing, over query terms, IDF(t) * TF-saturation(t, d). The
saturation factor depends only on the document, so it is stored as a sparse vector weight at
indexing time. The IDF factor depends on the visible corpus. Qdrant's IDF is suitable
for evaluation collections where the entire corpus is visible.

The one approximation is the average document length, which must be known at indexing time.
Chunks are length-bounded, so a constant works well; see ARCHITECTURE.md.
"""

import hashlib
import math
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from heapq import nsmallest

from nexus_rag.retrieval.text import analyze

K1 = 1.2
B = 0.75
AVERAGE_LENGTH = 120.0


@dataclass(slots=True, frozen=True)
class SparseEncoding:
    indices: list[int]
    values: list[float]


def term_id(term: str) -> int:
    """Stable 32-bit id. Python's ``hash`` is salted per process, so it cannot be used."""
    return int.from_bytes(hashlib.blake2b(term.encode(), digest_size=4).digest(), "big")


def encode_document(text: str) -> SparseEncoding:
    terms = analyze(text)
    norm = K1 * (1 - B + B * len(terms) / AVERAGE_LENGTH)
    weights: dict[int, float] = {}
    for term, frequency in Counter(terms).items():
        index = term_id(term)
        weight = frequency * (K1 + 1) / (frequency + norm)
        weights[index] = max(weight, weights.get(index, 0.0))
    return SparseEncoding(list(weights), list(weights.values()))


def encode_query(text: str) -> SparseEncoding:
    indices = list({term_id(term) for term in analyze(text)})
    return SparseEncoding(indices, [1.0] * len(indices))


class VisibleBM25:
    """Accumulate frequencies and matches from one authorized corpus snapshot."""

    def __init__(self, query: SparseEncoding) -> None:
        self._query_terms = set(query.indices)
        self._total = 0
        self._frequencies: Counter[int] = Counter()
        self._matches: list[tuple[uuid.UUID, dict[int, float]]] = []

    def add(self, passages: Iterable[tuple[uuid.UUID, str]]) -> None:
        for passage_id, text in passages:
            self._total += 1
            encoding = encode_document(text)
            matched = {
                term: weight
                for term, weight in zip(encoding.indices, encoding.values, strict=True)
                if term in self._query_terms
            }
            if matched:
                self._frequencies.update(matched.keys())
                self._matches.append((passage_id, matched))

    def ranked(self, limit: int) -> list[tuple[uuid.UUID, float]]:
        idf = {
            term: math.log1p((self._total - count + 0.5) / (count + 0.5))
            for term, count in self._frequencies.items()
        }
        scores = (
            (passage_id, math.fsum(weight * idf[term] for term, weight in matched.items()))
            for passage_id, matched in self._matches
        )
        return nsmallest(limit, scores, key=lambda hit: (-hit[1], hit[0]))
