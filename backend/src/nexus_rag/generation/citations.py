"""Parses and validates citation markers in generated answers."""

import re
from dataclasses import dataclass

_MARKER = re.compile(r"[^\S\n]?\[([0-9]{1,9}(?:\s*[,;]\s*[0-9]{1,9})*)\]")
_CLAIM_BREAK = re.compile(r"(?<=[.!?\]])\s+(?=[^\s\[])|\n+")


@dataclass(slots=True, frozen=True)
class CitationCheck:
    """``text`` contains only markers that resolve to a provided source."""

    text: str
    cited: list[int]
    invalid: list[int]


def validate_citations(answer: str, source_count: int) -> CitationCheck:
    cited: list[int] = []
    invalid: list[int] = []

    def replace(match: re.Match[str]) -> str:
        numbers = [int(n) for n in re.findall(r"\d+", match.group(1))]
        valid = [n for n in numbers if 1 <= n <= source_count]
        cited.extend(n for n in dict.fromkeys(valid) if n not in cited)
        invalid.extend(n for n in dict.fromkeys(numbers) if n not in valid and n not in invalid)
        if not valid:
            return ""
        lead = match.group()[0] if match.group()[0].isspace() else ""
        return lead + "".join(f"[{n}]" for n in valid)

    return CitationCheck(_MARKER.sub(replace, answer), cited, invalid)


def has_content(answer: str) -> bool:
    """False for answers that consist of nothing but citation markers."""
    return re.search(r"\w", _MARKER.sub("", answer)) is not None


def split_claims(answer: str) -> list[tuple[str, list[int]]]:
    """Split an answer into sentences, each with the sources cited in it."""
    claims = []
    for raw in _CLAIM_BREAK.split(answer):
        numbers = [int(n) for group in _MARKER.findall(raw) for n in re.findall(r"\d+", group)]
        text = _MARKER.sub("", raw).strip(" \n-*#")
        if text:
            claims.append((text, numbers))
    return claims
