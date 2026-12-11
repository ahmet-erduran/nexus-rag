"""Application settings, read from environment variables prefixed with ``NEXUS_``."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-only-secret-change-me-dev-only-secret"  # noqa: S105


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CsvList = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NEXUS_", env_file=".env", extra="ignore")

    # --- Runtime -----------------------------------------------------------
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    log_json: bool = True
    data_dir: Path = Path("data")

    # --- Services ----------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./data/nexus.db"
    # ":memory:" or a filesystem path selects Qdrant's embedded mode.
    qdrant_url: str = ":memory:"
    qdrant_api_key: SecretStr | None = None
    # Empty disables Redis: rate limiting becomes per-process.
    redis_url: str = ""
    job_backend: Literal["celery", "inline"] = "inline"

    # --- Authentication ----------------------------------------------------
    secret_key: SecretStr = SecretStr(INSECURE_DEFAULT_SECRET)
    # Comma separated Fernet keys; the first encrypts, all decrypt (rotation).
    encryption_keys: SecretStr = SecretStr("")
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cookie_secure: bool = True
    allow_registration: bool = True

    # --- HTTP --------------------------------------------------------------
    cors_origins: CsvList = Field(default_factory=list)
    allowed_hosts: CsvList = Field(default_factory=lambda: ["*"])
    # Only trust X-Real-IP when a proxy that overwrites it is in front.
    trust_proxy_headers: bool = False

    # --- Rate limits (requests per minute) -----------------------------------
    rate_limit_enabled: bool = True
    rate_limit_auth: int = 10
    rate_limit_chat: int = 30
    rate_limit_retrieve: int = 60
    rate_limit_upload: int = 60
    rate_limit_default: int = 300

    # --- Uploads -----------------------------------------------------------
    max_upload_bytes: int = 25 * 1024 * 1024
    max_archive_uncompressed_bytes: int = 200 * 1024 * 1024
    max_archive_ratio: int = 120
    max_pdf_pages: int = 2000
    max_csv_rows: int = 50_000
    max_extracted_chars: int = 10_000_000
    max_documents_per_kb: int = 5_000

    # --- Models ------------------------------------------------------------
    # "hashing" is a deterministic, non-semantic embedder for tests and smoke runs.
    embedding_backend: Literal["sentence-transformers", "hashing"] = "sentence-transformers"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_query_prefix: str = "Represent this sentence for searching relevant passages: "
    embedding_document_prefix: str = ""
    embedding_batch_size: int = 32
    # Small batches waste less padding on a CPU.
    reranker_batch_size: int = 8
    # More threads than this made both models slower on a 28-thread laptop.
    model_threads: int = Field(default=min(8, os.cpu_count() or 1), ge=1)
    reranker_backend: Literal["cross-encoder", "overlap"] = "cross-encoder"
    # Best-passage similarity below which a question counts as off topic. Depends on the model:
    # recalibrate with nexus-eval when changing it.
    embedding_min_similarity: float = Field(default=0.5, ge=-1, le=1)
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    model_device: str = "cpu"
    # Load models when the API starts instead of during the first question.
    preload_models: bool = False

    # --- Generation --------------------------------------------------------
    llm_timeout_seconds: float = 120.0
    # host:port entries that may resolve to private addresses (SSRF allow-list).
    llm_private_hosts: CsvList = Field(
        default_factory=lambda: ["ollama:11434", "host.docker.internal:11434", "localhost:11434"]
    )
    max_history_turns: int = 6

    # --- Evaluation --------------------------------------------------------
    eval_dataset_dir: Path = Path(__file__).resolve().parents[3] / "eval" / "dataset"

    @model_validator(mode="after")
    def _refuse_insecure_production(self) -> Self:
        if self.environment != "production":
            return self
        problems = []
        secret = self.secret_key.get_secret_value()
        if secret == INSECURE_DEFAULT_SECRET or len(secret) < 32:
            problems.append("NEXUS_SECRET_KEY must be a unique value of at least 32 characters")
        if not self.encryption_keys.get_secret_value():
            problems.append("NEXUS_ENCRYPTION_KEYS must contain at least one Fernet key")
        if "*" in self.cors_origins:
            problems.append("NEXUS_CORS_ORIGINS must not contain '*'")
        if problems:
            raise ValueError("; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
