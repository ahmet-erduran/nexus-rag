"""Approximate token counting without a model-specific vocabulary.

Providers tokenize differently and their vocabularies need a download, so chunk sizes and
context budgets use one offline heuristic. It is tuned to over-count slightly: exceeding a
model limit truncates evidence silently, while under-filling it costs little. Its measured
error against a real WordPiece tokenizer is in BENCHMARKS.md.
"""

import math
import re

_PIECES = re.compile(r"[^\W\d_]+|\d+|[^\w\s]|_")


def _cost(piece: str) -> int:
    if not piece.isascii():
        # Scripts without spaces and accented words split into many more pieces.
        return max(1, math.ceil(len(piece) / 2))
    if piece.isdigit():
        return math.ceil(len(piece) / 3)
    return 1 if len(piece) <= 7 else math.ceil(len(piece) / 6)


def count_tokens(text: str) -> int:
    return sum(_cost(match.group()) for match in _PIECES.finditer(text))
