"""Lexical analysis shared by BM25, the overlap reranker and lexical metrics."""

import re
from functools import lru_cache

import snowballstemmer

# Joined identifiers such as E-4102, v2.1 or user_id stay searchable as one term.
_TERM = re.compile(r"\w+(?:[-./]\w+)*")
_PART = re.compile(r"[-./_]")
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "may",
        "me",
        "might",
        "must",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "shall",
        "should",
        "so",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)
_stemmer = snowballstemmer.stemmer("english")


@lru_cache(maxsize=65_536)
def _stem(word: str) -> str:
    stemmed: str = _stemmer.stemWord(word)
    return stemmed


def analyze(text: str) -> list[str]:
    """Lower-case, split, drop stop words and stem. Identifiers also emit their parts."""
    terms: list[str] = []
    for match in _TERM.finditer(text.lower()):
        token = match.group()
        parts = [part for part in _PART.split(token) if part]
        if len(parts) > 1:
            terms.append(token)
        terms.extend(_stem(part) for part in parts if part not in STOPWORDS)
    return terms
