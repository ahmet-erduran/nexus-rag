"""Evaluation dataset loading and relevance labelling.

Questions are labelled with verbatim quotes from the documents instead of chunk ids. A
passage is relevant when it contains a complete quote, so the same labels stay valid for
every chunking strategy and chunk size.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

_WORDS = re.compile(r"\w+")


class Evidence(BaseModel):
    document: str
    quote: str

    @model_validator(mode="after")
    def _quote_has_words(self) -> "Evidence":
        if not _WORDS.search(self.quote):
            raise ValueError("Evidence must contain at least one word")
        return self


class EvalQuestion(BaseModel):
    id: str
    question: str
    category: Literal["lexical", "semantic", "distractor", "multi", "unanswerable"]
    split: Literal["dev", "test"]
    evidence: list[Evidence] = Field(default_factory=list)
    reference_answer: str = ""
    # Strings that a correct answer must contain, for an automatic correctness check.
    expected: list[str] = Field(default_factory=list)

    @property
    def answerable(self) -> bool:
        return self.category != "unanswerable"

    @model_validator(mode="after")
    def _evidence_matches_category(self) -> "EvalQuestion":
        if self.answerable != bool(self.evidence):
            raise ValueError(f"{self.id}: only unanswerable questions may lack evidence")
        return self


@dataclass(slots=True, frozen=True)
class EvalDocument:
    filename: str
    data: bytes


@dataclass(slots=True, frozen=True)
class EvalDataset:
    documents: list[EvalDocument]
    questions: list[EvalQuestion]
    fingerprint: str


def load_dataset(root: Path) -> EvalDataset:
    """Load ``documents/*`` and ``questions/*.jsonl``.

    Text is read with normalized newlines so that the fingerprint and results do not depend
    on Git's line ending settings.
    """
    documents = [
        EvalDocument(
            path.name,
            path.read_bytes()
            if path.suffix.lower() in {".pdf", ".docx"}
            else path.read_bytes().replace(b"\r\n", b"\n"),
        )
        for path in sorted((root / "documents").iterdir())
        if path.is_file()
    ]
    questions: list[EvalQuestion] = []
    for path in sorted((root / "questions").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                questions.append(EvalQuestion.model_validate_json(line))
    if not documents or not questions:
        raise ValueError(f"No evaluation dataset found in {root}")
    if len({q.id for q in questions}) != len(questions):
        raise ValueError("Question ids must be unique")
    digest = hashlib.sha256()
    for document in documents:
        digest.update(document.filename.encode() + b"\0" + document.data + b"\0")
    for question in questions:
        digest.update(json.dumps(question.model_dump(), sort_keys=True).encode())
    return EvalDataset(documents, questions, digest.hexdigest()[:16])


def words(text: str) -> str:
    """Case, punctuation and whitespace insensitive form used to match quotes."""
    return f" {' '.join(_WORDS.findall(text.lower()))} "


def covered_evidence(question: EvalQuestion, filename: str, passage_words: str) -> frozenset[int]:
    """Indexes of the question's evidence items contained in a passage."""
    return frozenset(
        index
        for index, evidence in enumerate(question.evidence)
        if evidence.document == filename and words(evidence.quote) in passage_words
    )
