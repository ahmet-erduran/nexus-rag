"""Data passed between ingestion stages."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Segment:
    """A run of text that shares one location in the source file."""

    text: str
    page: int | None = None
    section: str | None = None
    row: int | None = None


@dataclass(slots=True)
class ParsedDocument:
    segments: list[Segment]
    attributes: dict[str, Any] = field(default_factory=dict)
    page_count: int | None = None


@dataclass(slots=True)
class ChunkDraft:
    """A chunk before it has an identity. Offsets refer to the normalized document text."""

    text: str
    token_count: int
    char_start: int
    char_end: int
    section: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    row_start: int | None = None
    row_end: int | None = None

    @property
    def index_text(self) -> str:
        """Text that is embedded and indexed: the passage prefixed with its heading path."""
        return f"{self.section}\n{self.text}" if self.section else self.text
