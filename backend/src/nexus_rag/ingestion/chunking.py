"""Chunking strategies.

Every strategy is the same two steps: split segments into units that should stay whole,
then pack consecutive units into chunks of bounded size with optional overlap. Strategies
differ only in what a unit is and whether a section change forces a new chunk.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from nexus_rag.ingestion.tokens import count_tokens
from nexus_rag.ingestion.types import ChunkDraft, Segment


class ChunkStrategy(StrEnum):
    FIXED = "fixed"
    SENTENCE = "sentence"
    RECURSIVE = "recursive"
    SECTION = "section"


class ChunkingConfig(BaseModel):
    strategy: ChunkStrategy = ChunkStrategy.SECTION
    # The upper bound keeps chunks inside the 512-token window of the default embedder,
    # with room for the section heading that is prepended.
    chunk_size: int = Field(default=220, ge=32, le=420)
    chunk_overlap: int = Field(default=40, ge=0, le=200)

    @model_validator(mode="after")
    def _overlap_below_half(self) -> "ChunkingConfig":
        if self.chunk_overlap > self.chunk_size // 2:
            raise ValueError("chunk_overlap must be at most half of chunk_size")
        return self


# The break is after closing punctuation and before something that starts a sentence.
_SENTENCE_END = re.compile(
    r"(?:(?<=[.!?\u2026\u3002\uff01\uff1f])|(?<=[.!?][\"')\]]))\s+(?=[\"'(\[]?[^\W_a-z])"
)
_ABBREVIATION = re.compile(
    r"(?:\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|No|Fig|Eq|Inc|Ltd|Co|approx|e\.g|i\.e)|\b[A-Z])\.$"
)
_PARAGRAPH = re.compile(r"\n{2,}")
_WORD = re.compile(r"\S+")
# Longer than any natural word: base64 blobs, or scripts written without spaces.
_MAX_WORD_CHARS = 60


@dataclass(slots=True)
class _Unit:
    start: int
    end: int
    tokens: int
    segment: Segment


def document_text(segments: list[Segment]) -> str:
    """The canonical text that chunk offsets refer to."""
    return "\n\n".join(segment.text for segment in segments)


def chunk_segments(segments: list[Segment], config: ChunkingConfig) -> list[ChunkDraft]:
    text = document_text(segments)
    units: list[_Unit] = []
    offset = 0
    for segment in segments:
        for start, end in _split(segment.text, config):
            units.append(
                _Unit(offset + start, offset + end, count_tokens(segment.text[start:end]), segment)
            )
        offset += len(segment.text) + 2
    return list(_pack(units, text, config))


def _split(text: str, config: ChunkingConfig) -> Iterator[tuple[int, int]]:
    if config.strategy is ChunkStrategy.FIXED:
        yield from _words(text, 0, len(text))
    elif config.strategy is ChunkStrategy.SENTENCE:
        yield from _sentences(text, 0, len(text), config.chunk_size)
    else:
        for start, end in _between(_PARAGRAPH, text, 0, len(text)):
            if count_tokens(text[start:end]) <= config.chunk_size:
                yield start, end
            else:
                yield from _sentences(text, start, end, config.chunk_size)


def _between(
    pattern: re.Pattern[str], text: str, start: int, end: int
) -> Iterator[tuple[int, int]]:
    position = start
    for match in pattern.finditer(text, start, end):
        if match.start() > position:
            yield position, match.start()
        position = match.end()
    if position < end:
        yield position, end


def _sentences(text: str, start: int, end: int, limit: int) -> Iterator[tuple[int, int]]:
    pending: int | None = None
    for s, e in _between(_SENTENCE_END, text, start, end):
        begin = s if pending is None else pending
        if e < end and _ABBREVIATION.search(text, begin, e):
            pending = begin
            continue
        pending = None
        if count_tokens(text[begin:e]) <= limit:
            yield begin, e
        else:
            yield from _words(text, begin, e)
    if pending is not None:
        yield from _words(text, pending, end)


def _words(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    for match in _WORD.finditer(text, start, end):
        for piece in range(match.start(), match.end(), _MAX_WORD_CHARS):
            yield piece, min(piece + _MAX_WORD_CHARS, match.end())


def _pack(units: list[_Unit], text: str, config: ChunkingConfig) -> Iterator[ChunkDraft]:
    by_section = config.strategy is ChunkStrategy.SECTION
    window: list[_Unit] = []
    tokens = 0
    fresh = 0  # units in the window that no emitted chunk contains yet
    for unit in units:
        section_changed = (
            by_section and window and window[-1].segment.section != unit.segment.section
        )
        if window and (section_changed or tokens + unit.tokens > config.chunk_size):
            if fresh:
                yield _draft(window, text)
            # Overlap never crosses a section boundary: it would mislabel the text.
            window = [] if section_changed else _tail(window, config.chunk_overlap)
            tokens = sum(u.tokens for u in window)
            while window and tokens + unit.tokens > config.chunk_size:
                tokens -= window.pop(0).tokens
            fresh = 0
        window.append(unit)
        tokens += unit.tokens
        fresh += 1
    if fresh:
        yield _draft(window, text)


def _tail(window: list[_Unit], overlap: int) -> list[_Unit]:
    kept: list[_Unit] = []
    total = 0
    for unit in reversed(window):
        total += unit.tokens
        if total > overlap:
            break
        kept.append(unit)
    return kept[::-1]


def _draft(window: list[_Unit], text: str) -> ChunkDraft:
    start, end = window[0].start, window[-1].end
    pages = [u.segment.page for u in window if u.segment.page is not None]
    rows = [u.segment.row for u in window if u.segment.row is not None]
    body = text[start:end]
    return ChunkDraft(
        text=body,
        token_count=count_tokens(body),
        char_start=start,
        char_end=end,
        section=window[0].segment.section,
        page_start=min(pages, default=None),
        page_end=max(pages, default=None),
        row_start=min(rows, default=None),
        row_end=max(rows, default=None),
    )
