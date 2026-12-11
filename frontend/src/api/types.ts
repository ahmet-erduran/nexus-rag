// Mirrors backend/src/nexus_rag/api/schemas.py.

export type Role = "owner" | "editor" | "viewer";
export type RetrievalMode = "dense" | "bm25" | "hybrid";
export type ChunkStrategy = "fixed" | "sentence" | "recursive" | "section";

export interface User {
  id: string;
  email: string;
  display_name: string;
}

export interface Session {
  access_token: string;
  expires_in: number;
  user: User;
}

export interface Page<T> {
  items: T[];
  total: number;
}

export interface ChunkingConfig {
  strategy: ChunkStrategy;
  chunk_size: number;
  chunk_overlap: number;
}

export interface RetrievalConfig {
  mode: RetrievalMode;
  rerank: boolean;
  top_k: number;
  candidate_k: number;
  rrf_k: number;
  dense_weight: number;
  bm25_weight: number;
  min_dense_score: number | null;
  min_term_coverage: number;
  context_token_budget: number;
}

export interface KnowledgeBase {
  id: string;
  name: string;
  description: string;
  role: Role;
  chunking: ChunkingConfig;
  retrieval: RetrievalConfig;
  embedding_model: string;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface Member {
  user_id: string;
  email: string;
  display_name: string;
  role: Role;
}

export interface NexusDocument {
  id: string;
  knowledge_base_id: string;
  uploader_id: string | null;
  filename: string;
  file_type: string;
  size_bytes: number;
  restricted: boolean;
  status: "pending" | "processing" | "ready" | "failed";
  error: string | null;
  version: number;
  indexed_version: number | null;
  page_count: number | null;
  chunk_count: number;
  token_count: number;
  updated_at: string;
}

export interface Chunk {
  id: string;
  document_id: string;
  ordinal: number;
  text: string;
  section: string | null;
  token_count: number;
  page_start: number | null;
  page_end: number | null;
  row_start: number | null;
  row_end: number | null;
  injection_flags: string[];
}

export interface ChunkContext {
  filename: string;
  file_type: string;
  chunk: Chunk;
  before: Chunk | null;
  after: Chunk | null;
}

export interface Source {
  number: number;
  chunk_id: string;
  document_id: string;
  filename: string;
  location: string;
  section: string | null;
  snippet: string;
  injection_flags: string[];
}

export interface AnswerMetrics {
  provider: string;
  model: string;
  search_query: string;
  input_tokens: number;
  output_tokens: number;
  tokens_reported: boolean;
  cost_usd: number | null;
  retrieval_ms: number;
  generation_ms: number;
  first_token_ms: number | null;
  context_tokens: number;
  refusal_reason: string | null;
  uncited_claims: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  refused: boolean;
  citations: Source[];
  metrics: Partial<AnswerMetrics>;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export type ChatEvent =
  | { event: "sources"; data: { query: string; sources: Source[] } }
  | { event: "token"; data: { text: string } }
  | {
      event: "done";
      data: {
        conversation_id: string;
        message_id: string;
        text: string;
        refused: boolean;
        citations: Source[];
        metrics: AnswerMetrics;
      };
    }
  | { event: "error"; data: { code: string; message: string } };

export interface RetrieveResult {
  config: RetrievalConfig;
  query_terms: string[];
  hits: {
    chunk_id: string;
    filename: string;
    location: string;
    section: string | null;
    text: string;
    token_count: number;
    rank: number;
    scores: Record<string, number>;
    injection_flags: string[];
  }[];
  stages: {
    name: string;
    duration_ms: number;
    results: { chunk_id: string; rank: number; score: number }[];
  }[];
  candidates: Record<string, string>;
  evidence: { signal: string; score: number; threshold: number; sufficient: boolean };
  context: {
    text: string;
    token_count: number;
    token_budget: number;
    skipped_duplicates: number;
    skipped_budget: number;
  };
  total_ms: number;
  dropped: number;
}

export type Provider = "openai" | "anthropic" | "ollama";

export interface ModelConfig {
  id: string;
  name: string;
  provider: Provider;
  model: string;
  base_url: string | null;
  has_api_key: boolean;
  temperature: number | null;
  max_output_tokens: number;
  input_price: number | null;
  output_price: number | null;
  is_default: boolean;
}

export interface UsageTotals {
  questions: number;
  refused: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  unpriced_questions: number;
  avg_retrieval_ms: number;
  avg_generation_ms: number;
}

export interface Usage {
  days: number;
  totals: UsageTotals;
  by_model: (UsageTotals & { provider: string; model: string })[];
  by_day: { day: string; questions: number; input_tokens: number; output_tokens: number }[];
}

export interface MetricEstimate {
  mean: number;
  ci95: [number, number];
}

export interface StrategyReport {
  metrics: Record<string, MetricEstimate>;
  by_category: Record<string, Record<string, number>>;
  latency_ms: { p50: number; p95: number };
  versus_baseline?: Record<string, { difference: number; ci95: [number, number] }>;
}

export interface Evaluation {
  id: string;
  status: "pending" | "running" | "completed" | "failed";
  error: string | null;
  config: { strategies?: string[]; chunking?: ChunkingConfig };
  created_at: string;
  finished_at: string | null;
}

export interface EvaluationDetail extends Evaluation {
  results: {
    dataset: {
      fingerprint: string;
      documents: number;
      questions: number;
      answerable: number;
      chunks: number;
    };
    environment: { embedding_model: string; reranker_model: string; device: string };
    strategies: Record<string, StrategyReport>;
  } | null;
}

export interface System {
  version: string;
  embedding_model: string;
  reranker_model: string;
  max_upload_bytes: number;
  accepted_extensions: string[];
}
