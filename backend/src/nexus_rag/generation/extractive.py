"""Answers by quoting the most relevant sentences. No language model is involved."""

import re

from nexus_rag.generation.context import ContextSource
from nexus_rag.retrieval.text import analyze

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def extractive_answer(question: str, sources: list[ContextSource], max_sentences: int = 3) -> str:
    query = set(analyze(question))
    scored: list[tuple[float, int, int, str]] = []
    for position, source in enumerate(sources):
        for index, sentence in enumerate(_SENTENCE.split(source.hit.chunk.text)):
            terms = set(analyze(sentence))
            if len(terms) < 3:
                continue
            overlap = len(query & terms) / (len(query) or 1)
            # A small bonus for retrieval rank breaks ties between sources.
            scored.append((overlap + 0.1 / (position + 1), source.number, index, sentence.strip()))
    best = sorted(scored, key=lambda item: -item[0])[:max_sentences]
    if not best:
        first = sources[0]
        return f"{first.hit.chunk.text[:300].strip()} [{first.number}]"
    best.sort(key=lambda item: (item[1], item[2]))
    return "\n\n".join(f"{sentence} [{number}]" for _, number, _, sentence in best)
