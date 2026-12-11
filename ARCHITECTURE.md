# Architecture

## Overview

```mermaid
flowchart LR
  browser["Browser<br/>React"] -->|HTTPS| web["nginx<br/>static files, proxy"]
  web -->|/api| api["API<br/>FastAPI"]
  api --> pg[("PostgreSQL<br/>source of truth")]
  api --> qd[("Qdrant<br/>derived index")]
  api --> rd[("Redis<br/>queue, rate limits")]
  rd --> worker["Worker<br/>Celery"]
  worker --> pg
  worker --> qd
  api --- files[("Upload volume")]
  worker --- files
  api -->|streaming| llm["Model provider<br/>Ollama, OpenAI-compatible, Anthropic"]
```

The API and the worker are one Python package with two entry points. Embedding and reranking models
run inside these processes, on the CPU by default.

**PostgreSQL decides, Qdrant only suggests.** The vector index holds ids, versions and access
attributes, but no text. Every search result is looked up in PostgreSQL, which drops anything
outdated, deleted or not visible to the caller. The index can therefore lag behind or be rebuilt
without returning wrong data.

## Ingestion

```mermaid
sequenceDiagram
  participant U as User
  participant A as API
  participant P as PostgreSQL
  participant W as Worker
  participant Q as Qdrant
  U->>A: upload
  A->>A: check role, type, content, size; hash
  A->>P: insert document (pending)
  Note over A,P: a unique key on knowledge base and hash<br/>makes identical uploads one document
  A-->>U: 202
  A->>W: job (document, version)
  W->>W: parse, normalize, chunk, scan, embed
  W->>Q: write vectors of the new version
  W->>P: swap chunks and indexed_version in one transaction
  W->>Q: delete vectors of the old version
```

The order in the last three steps is what makes updates safe:

| Crash after | Effect |
|---|---|
| writing new vectors | Their version does not match `indexed_version`, so PostgreSQL drops them. The old version stays searchable |
| the transaction | The new version is live. Old vectors are dropped when loaded, and removed by the retry |

Jobs are delivered at least once. Chunk ids are derived from document, version and position, so
running a job twice writes the same rows. A job for a version that is no longer current does nothing.

## Question answering

```mermaid
flowchart TD
  q[Question] --> auth{Member of the<br/>knowledge base?}
  auth -->|no| e404[404]
  auth -->|yes| rw[Rewrite follow-up question<br/>only with history]
  rw --> d[Dense search]
  rw --> b[BM25 search]
  d --> load[Load passages from PostgreSQL:<br/>version and access check]
  b --> load
  load --> rrf[Reciprocal rank fusion]
  rrf --> ce[Cross-encoder reranking]
  ce --> gate{On topic?}
  gate -->|no| ref[Refuse without a model call]
  gate -->|yes| ctx[Build context:<br/>deduplicate, token budget, delimiters]
  ctx --> gen[Stream from the model]
  gen --> cit[Validate citations]
  cit --> save[Save turn and usage]
```

## Modules

| Package (`backend/src/nexus_rag`) | Responsibility | May import |
|---|---|---|
| `ingestion` | Validate, parse, chunk, index documents | `embeddings`, `retrieval.store`, `db` |
| `embeddings` | `Embedder` interface and implementations | |
| `retrieval` | BM25 encoding, fusion, reranking, vector store, pipeline | `embeddings` |
| `generation` | Context, prompts, providers, citations | `retrieval` types |
| `evaluation` | Dataset, metrics, runner, `nexus-eval` | the same pipeline as production |
| `services` | Use cases, access rules, jobs | all of the above |
| `api`, `worker` | HTTP and Celery adapters | `services` |
| `security` | Passwords, tokens, encryption, rate limits, address checks | |
| `container.py` | Builds and connects all objects | everything |

`Embedder`, `Reranker`, `LLMProvider` and `JobQueue` are protocols. The tests replace the models
with deterministic implementations and run everything else unchanged.

## Data model

```mermaid
erDiagram
  USER ||--o{ KNOWLEDGE_BASE : owns
  USER ||--o{ KNOWLEDGE_BASE_MEMBER : "is"
  KNOWLEDGE_BASE ||--o{ KNOWLEDGE_BASE_MEMBER : has
  KNOWLEDGE_BASE ||--o{ DOCUMENT : contains
  DOCUMENT ||--o{ CHUNK : "split into"
  KNOWLEDGE_BASE ||--o{ CONVERSATION : about
  CONVERSATION ||--o{ MESSAGE : contains
  USER ||--o{ PROVIDER_CONFIG : stores
  USER ||--o{ REFRESH_TOKEN : has
  USER ||--o{ USAGE_EVENT : causes
  USER ||--o{ EVALUATION_RUN : starts
```

## Access rules

| | Owner | Editor | Viewer | Others |
|---|---|---|---|---|
| Search, chat, read shared documents | yes | yes | yes | 404 |
| Upload, replace, delete visible documents | yes | yes | 403 | 404 |
| See restricted documents | all | own uploads | own uploads | 404 |
| Settings, members, deletion of the knowledge base | yes | 403 | 403 | 404 |

Conversations, model configurations, usage and evaluations are private to their user.

## Decisions

### One Qdrant collection per knowledge base
Each knowledge base has a separate vector index and can delete it in one call. The cost is memory per collection: Qdrant advises against
thousands of them. An installation with very many knowledge bases should move to one collection
partitioned by tenant; `VectorStore` is the only class to change.

### BM25 over visible passages

For user requests, PostgreSQL selects the current indexed passages visible to that caller. The
application computes both the corpus size and the term document frequencies from that single
snapshot before scoring. A member's corpus consists of shared passages and their own restricted
passages. Owners can search every published passage in their knowledge base. The evaluator can
use Qdrant's sparse index and collection-wide IDF for a fully visible synthetic corpus.

Both paths use the same English lexical analyzer and a fixed average passage length of 120 terms.
Query-time scoring scans the authorized corpus in batches. This trades higher per-query CPU cost
on large collections for exact visibility and immediate handling of visibility changes. Existing
knowledge bases can use the new scoring path with their current indexed passages.

### Document deduplication within visibility

Shared uploads deduplicate across the knowledge base. Restricted uploads deduplicate within the
uploader's restricted documents. Replacing and changing visibility enforce the same keys. When a
visibility change would produce a duplicate in the destination scope, the operation returns a
conflict and preserves both existing documents. The upload limit counts the caller's visible
documents.

### Fusion in our own code
Qdrant can fuse results itself. Doing it here costs microseconds and keeps the ranks of every stage
available to the debugger.

### The evidence gate uses similarity, not the reranker
The first version refused when the cross-encoder score was below 0.05. The benchmark showed that
this refused a quarter of the answerable test questions, because the model orders passages well but
scores many correct paraphrases near zero. The gate now only stops off-topic questions, using cosine
similarity with a threshold that belongs to the embedding model. See [BENCHMARKS.md](BENCHMARKS.md).

### Celery, with an in-process alternative
Embedding a large PDF takes minutes and must survive a restart, so it does not belong in the web
process. `InlineJobQueue` runs the same functions in-process for tests and development, but loses
queued jobs when the process stops.

### Models inside the processes
A separate inference server would share memory between API and worker. For one host, that does not
justify another service. `Embedder` and `Reranker` are the places to add a remote implementation.

### Labels are quotes, not chunk ids
Evaluation questions are labelled with verbatim quotes. A passage is relevant if it contains the
quote, so one set of labels can compare chunking strategies.

### Streaming before validation
Tokens are shown as they arrive, and citations are validated on the complete text. The final event
carries the corrected answer, which is what is stored and shown afterwards. A leading refusal
marker is held back and never reaches the user.

## Failure behaviour

| Failure | Behaviour |
|---|---|
| Redis down | Uploads are stored and marked failed with a reason, and can be retried. Rate limits fall back to per-process counters |
| Qdrant down | Search and chat return 503. Ingestion is retried with increasing delays |
| Worker killed | The job is delivered again |
| Model provider down | The stream ends with an `error` event. Nothing is saved, and the question returns to the input field |
| Client disconnects | Generation is cancelled. The turn is not saved and its usage is not counted |
| Embedding model changed | Search asks for a re-index, because old and new vectors are not comparable |

## Scaling

The web evaluator uses a private in-memory Qdrant instance. The CLI can use an explicitly selected
server, with its own evaluation collection namespace. PostgreSQL still stores web evaluation jobs
and completed reports. Chat messages store the source document IDs used by each assistant turn,
including dependencies carried via history, so later reads can recheck their visibility.

API and worker are stateless apart from the shared upload volume, so both can be replicated. For
more than one host, implement `FileStorage` for object storage. Start with more workers, because
embedding during ingestion is the first bottleneck, then give the reranker a GPU
(`NEXUS_MODEL_DEVICE=cuda` with a CUDA build of PyTorch, which is untested).
