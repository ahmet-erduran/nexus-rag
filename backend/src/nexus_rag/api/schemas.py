"""Request and response models of the HTTP API."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

from nexus_rag.evaluation.retrieval_eval import STRATEGIES
from nexus_rag.generation.types import ProviderKind
from nexus_rag.ingestion.chunking import ChunkingConfig
from nexus_rag.retrieval.pipeline import RetrievalConfig, RetrievalMode

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Request(BaseModel):
    """Unknown fields are rejected, so clients cannot set server-controlled attributes."""

    model_config = ConfigDict(extra="forbid")


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int


# --- Authentication ---------------------------------------------------------


class RegisterRequest(Request):
    email: EmailStr
    display_name: Name
    # Length is the main strength requirement; the maximum bounds hashing cost.
    password: SecretStr = Field(min_length=10, max_length=256)


class LoginRequest(Request):
    email: EmailStr
    password: SecretStr = Field(max_length=256)


class UserResponse(Response):
    id: uuid.UUID
    email: str
    display_name: str


class SessionResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: UserResponse


# --- Knowledge bases --------------------------------------------------------


class KnowledgeBaseCreate(Request):
    name: Name
    description: str = Field(default="", max_length=2000)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)


class KnowledgeBaseUpdate(Request):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=2000)
    chunking: ChunkingConfig | None = None
    retrieval: RetrievalConfig | None = None


class KnowledgeBaseResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    role: Literal["owner", "editor", "viewer"]
    chunking: ChunkingConfig
    retrieval: RetrievalConfig
    embedding_model: str
    document_count: int
    created_at: datetime
    updated_at: datetime


class MemberRequest(Request):
    email: EmailStr
    role: Literal["viewer", "editor"]


class MemberResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: Literal["owner", "editor", "viewer"]


class ReindexResponse(BaseModel):
    documents: int


# --- Documents --------------------------------------------------------------


class DocumentUpdate(Request):
    restricted: bool


class DocumentResponse(Response):
    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    uploader_id: uuid.UUID | None
    filename: str
    file_type: str
    size_bytes: int
    content_hash: str
    restricted: bool
    status: str
    error: str | None
    version: int
    indexed_version: int | None
    attributes: dict[str, Any]
    page_count: int | None
    chunk_count: int
    token_count: int
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None


class UploadResponse(BaseModel):
    document: DocumentResponse
    # True when identical content already existed and nothing was created.
    duplicate: bool


class ChunkResponse(Response):
    id: uuid.UUID
    document_id: uuid.UUID
    ordinal: int
    text: str
    section: str | None
    token_count: int
    page_start: int | None
    page_end: int | None
    row_start: int | None
    row_end: int | None
    injection_flags: list[str]


class ChunkContextResponse(BaseModel):
    """A passage with its neighbours, for source previews."""

    filename: str
    file_type: str
    chunk: ChunkResponse
    before: ChunkResponse | None
    after: ChunkResponse | None


# --- Retrieval and chat -----------------------------------------------------


class RetrievalOverrides(Request):
    """Per-request changes to the knowledge base defaults."""

    mode: RetrievalMode | None = None
    rerank: bool | None = None
    top_k: int | None = Field(default=None, ge=1, le=50)
    candidate_k: int | None = Field(default=None, ge=1, le=200)
    rrf_k: int | None = Field(default=None, ge=1, le=1000)
    dense_weight: float | None = Field(default=None, ge=0, le=10)
    bm25_weight: float | None = Field(default=None, ge=0, le=10)

    def values(self) -> dict[str, object]:
        return self.model_dump(exclude_none=True)


class RetrieveRequest(Request):
    query: Question
    overrides: RetrievalOverrides = Field(default_factory=RetrievalOverrides)


class StageResult(BaseModel):
    chunk_id: uuid.UUID
    rank: int
    score: float


class StageResponse(BaseModel):
    name: str
    duration_ms: float
    results: list[StageResult]


class HitResponse(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    location: str
    section: str | None
    text: str
    token_count: int
    rank: int
    scores: dict[str, float]
    injection_flags: list[str]


class EvidenceResponse(Response):
    signal: str
    score: float
    threshold: float
    sufficient: bool


class ContextResponse(BaseModel):
    text: str
    token_count: int
    token_budget: int
    skipped_duplicates: int
    skipped_budget: int


class RetrieveResponse(BaseModel):
    config: RetrievalConfig
    query_terms: list[str]
    hits: list[HitResponse]
    stages: list[StageResponse]
    # Labels for passages that appear in a stage but not in the final hits.
    candidates: dict[uuid.UUID, str]
    evidence: EvidenceResponse
    context: ContextResponse
    total_ms: float
    dropped: int


class ChatRequest(Request):
    question: Question
    conversation_id: uuid.UUID | None = None
    model_config_id: uuid.UUID | None = None
    overrides: RetrievalOverrides = Field(default_factory=RetrievalOverrides)


class ConversationResponse(Response):
    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageResponse(Response):
    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    refused: bool
    citations: list[dict[str, Any]]
    metrics: dict[str, Any]
    created_at: datetime


class ConversationDetail(ConversationResponse):
    messages: list[MessageResponse]


# --- Model configurations ---------------------------------------------------


class ModelConfigBase(Request):
    name: Name
    provider: Literal["openai", "anthropic", "ollama"]
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    base_url: str | None = Field(default=None, max_length=500)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_output_tokens: int = Field(default=1024, ge=64, le=32_000)
    input_price: float | None = Field(default=None, ge=0)
    output_price: float | None = Field(default=None, ge=0)
    is_default: bool = False

    @model_validator(mode="after")
    def _both_prices_or_none(self) -> Self:
        if (self.input_price is None) != (self.output_price is None):
            raise ValueError("Set both prices or neither")
        return self


class ModelConfigCreate(ModelConfigBase):
    api_key: SecretStr | None = Field(default=None, max_length=1000)


class ModelConfigUpdate(ModelConfigBase):
    # Omitted keeps the stored key; an empty string removes it.
    api_key: SecretStr | None = Field(default=None, max_length=1000)


class ModelConfigResponse(Response):
    """Never contains the API key, only whether one is stored."""

    id: uuid.UUID
    name: str
    provider: ProviderKind
    model: str
    base_url: str | None
    has_api_key: bool
    temperature: float | None
    max_output_tokens: int
    input_price: float | None
    output_price: float | None
    is_default: bool


class ModelTestResponse(BaseModel):
    ok: bool
    message: str
    latency_ms: float | None = None


# --- Usage, evaluation, system ----------------------------------------------


class UsageTotals(BaseModel):
    questions: int
    refused: int
    input_tokens: int
    output_tokens: int
    # Sum over events with a known price, and how many events have none.
    cost_usd: float
    unpriced_questions: int
    avg_retrieval_ms: float
    avg_generation_ms: float


class UsageByModel(UsageTotals):
    provider: str
    model: str


class UsageByDay(BaseModel):
    day: str
    questions: int
    input_tokens: int
    output_tokens: int


class UsageResponse(BaseModel):
    days: int
    totals: UsageTotals
    by_model: list[UsageByModel]
    by_day: list[UsageByDay]


class EvaluationCreate(Request):
    strategies: list[str] = Field(default_factory=lambda: list(STRATEGIES), min_length=1)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)

    @model_validator(mode="after")
    def _known_strategies(self) -> Self:
        unknown = set(self.strategies) - set(STRATEGIES)
        if unknown:
            raise ValueError(f"Unknown strategies: {', '.join(sorted(unknown))}")
        self.strategies = list(dict.fromkeys(self.strategies))
        return self


class EvaluationResponse(Response):
    id: uuid.UUID
    status: str
    config: dict[str, Any]
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class EvaluationDetail(EvaluationResponse):
    results: dict[str, Any] | None


class SystemResponse(BaseModel):
    version: str
    embedding_model: str
    reranker_model: str
    allow_registration: bool
    max_upload_bytes: int
    accepted_extensions: list[str]
