# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Ingestion of PDF, DOCX, Markdown, HTML, CSV and text files, with four chunking strategies,
  deduplication, versioned updates and background processing.
- Dense, BM25 and hybrid retrieval with reciprocal rank fusion and cross-encoder reranking, and a
  debugger for every stage.
- Streamed answers with validated citations, conversations and refusals. Providers: Ollama,
  OpenAI-compatible, Anthropic, and an extractive mode without a model.
- Accounts, knowledge base roles, restricted documents, encrypted provider keys, rate limits.
- Evaluation dataset and tools: retrieval and answer metrics, confidence intervals, `nexus-eval`.
- Web interface, Docker Compose deployment, CI workflow, smoke test.

### Changed during development

- The evidence gate uses embedding similarity instead of the reranker score, which had refused
  a quarter of the answerable test questions.
- Reranking uses smaller batches and at most 8 threads, which cut its time by more than half.

### Fixed during development

- The OpenAI and Anthropic clients followed redirects and could so bypass the address check.
- nginx kept the old address of the API after its container was replaced and answered with 502.
- The first question after a start took 20 seconds, because models were loaded on demand.
- Cached models took more than two minutes to load without an internet connection.
- A short connection failure to Qdrant ended a search. It is now tried twice.
- The refusal marker could appear inside an answer, and an answer could consist of a bare `[1]`. Both
  now count as refusals.
- An unreachable Qdrant caused a generic error 500 instead of 503 with an explanation.
- If Qdrant failed while a document was being restricted, the index kept offering its passages to
  members. No text was shown, but missing results revealed which questions they matched. The index is
  now updated first, and the number of dropped candidates is shown only to the owner.
- Many simultaneous calls to `/retrieve` could use up the database connections and fail after 30
  seconds, because each request held one connection while waiting for another.
- The in-process job queue could block its event loop forever when waiting for a job that had just
  finished. This occasionally stopped the test suite.
