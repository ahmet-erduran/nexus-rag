# Product Requirements: Nexus RAG

## Problem

Organizations hold knowledge in PDFs, Word files, exports and wikis. General-purpose chatbots
cannot see those files, and when they are pasted in, answers come back without a way to check them.
Teams that cannot send documents to a third party need something they can run themselves.

## Goal

Let a user upload documents into an isolated knowledge base and ask questions in natural language.
Every answer is either grounded in cited passages the user is allowed to read, or is an explicit
"not enough evidence" response.

## Users

| User | Need |
|---|---|
| Knowledge worker | Ask a question, get a short answer, click through to the source page |
| Knowledge base owner | Control who can read what, see whether files were processed |
| AI engineer | See why a passage was retrieved, compare strategies with numbers |
| Operator | Deploy with one command, keep data and keys in-house |

## Scope and acceptance criteria

Status for each criterion, with the evidence for it, is tracked in [TASKS.md](TASKS.md).

### Ingestion
- **ING-1** PDF, DOCX, TXT, Markdown, CSV and HTML files parse to normalized text.
- **ING-2** PDF chunks carry page numbers; CSV chunks carry row numbers; headed formats carry section paths.
- **ING-3** Four chunking strategies are selectable per knowledge base, with size and overlap.
- **ING-4** Uploading identical bytes twice to one knowledge base creates one document.
- **ING-5** Processing is in the background; status moves `pending → processing → ready | failed`, with a readable reason on failure.
- **ING-6** Replacing a document never leaves a window in which it is unsearchable, and never leaves old text retrievable afterwards.
- **ING-7** Deleting a document makes it unretrievable immediately.

### Retrieval
- **RET-1** Dense, BM25, hybrid (RRF) and reranked retrieval are selectable per request.
- **RET-2** Candidate depth, top-k, RRF constant, fusion weights and reranking are configurable.
- **RET-3** A debug endpoint and UI show each stage's results, scores, ranks and timings.

### Generation
- **GEN-1** OpenAI-compatible, Anthropic and Ollama providers work behind one interface.
- **GEN-2** Context never exceeds the configured token budget.
- **GEN-3** Citations in an answer always resolve to passages that were in the context.
- **GEN-4** Answers stream; conversations persist and follow-up questions use them.
- **GEN-5** Off-topic questions are refused without calling the model. Questions whose answer is missing from a fitting document are left to the model, which is instructed to refuse. (Revised after measurement: no retrieval score separates the second kind, see BENCHMARKS.md.)
- **GEN-6** Instructions inside documents are treated as data; suspicious passages are flagged.

### Evaluation
- **EVAL-1** Recall@K, Precision@K, MRR, nDCG, latency, token usage and cost are computed by one reproducible command.
- **EVAL-2** The dataset is original, versioned in the repository, and labelled independently of chunking.
- **EVAL-3** Published numbers come from a stored result file that records configuration and environment.

### Security
- **SEC-1** A user cannot list, read, search, chat with, download or delete another user's private documents. Automated tests cover each path.
- **SEC-2** Restricted documents are invisible to other members of a shared knowledge base.
- **SEC-3** Provider API keys are encrypted at rest and never returned by the API.
- **SEC-4** Uploads are checked for type, content, size and decompression ratio.
- **SEC-5** Login and expensive endpoints are rate limited.

### Operations
- **OPS-1** `docker compose up` starts the full system.
- **OPS-2** The default test suite runs with no network, no services and no model downloads.
- **OPS-3** Schema changes go through migrations.

## Non-goals for 0.1

SSO/SAML, OCR for scanned PDFs, connectors (Drive, SharePoint), multi-region or Kubernetes
deployment, agentic multi-step retrieval, fine-tuning.
