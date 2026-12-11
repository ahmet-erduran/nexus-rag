# Nexus RAG

Nexus RAG is a self-hostable document question-answering platform. Upload documents, inspect the
passages retrieved for a question, and trace citations back to the corresponding source text.

![A question, its answer and the cited passages](docs/chat.jpg)

- **Documents:** PDF, DOCX, Markdown, HTML, CSV and text, with page, row and section references.
  Updates and deletions take effect without stale results.
- **Retrieval:** dense, BM25 and hybrid search with rank fusion and cross-encoder reranking. A debugger
  shows each passage's rank and score in every stage.
- **Answers:** streamed from Ollama, OpenAI-compatible servers or Anthropic, with citation numbers
  checked against the passages supplied to the model.
  Without any language model, it quotes the best matching sentences.
- **Access:** members with roles, restricted documents, encrypted API keys.
- **Evaluation:** a labelled dataset, six compared strategies, confidence intervals, in the terminal
  or the browser.

Version 0.1 targets a single-host portfolio preview. Review the [limitations](#limitations) before
processing confidential documents.

## Quick start

Install Docker with Compose v2 and Python 3. Allocate at least 4 GB to Docker for the core services.
Ollama adds memory requirements that depend on the model. Run these commands from the project root.

```bash
python scripts/create_env.py        # writes .env with random secrets
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 300
```

Open [localhost:8080](http://localhost:8080), create an account and a knowledge base, and upload a
sample file. If the port is taken, change `NEXUS_PORT` in `.env`. The first build needs registry
and package access. Hugging Face supplies two retrieval models (about 220 MB). The bundled
extractive mode can run offline after caching those weights. Keep the demo on loopback. For a TLS
deployment set `NEXUS_COOKIE_SECURE=true`.

Check the installation from end to end:

```bash
python scripts/smoke_test.py http://127.0.0.1:8080
```

### Add a language model

**Local, with Ollama:**

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull qwen2.5:1.5b
```

Open **Models → Add model** and save the suggested values. This small model suits a local first try.

**Hosted:** choose *Anthropic* or *OpenAI-compatible* and enter your API key. The question and the
selected passages are then sent to that provider.

## How it works

```mermaid
flowchart LR
  files[Files] --> worker["Worker<br/>parse, chunk, embed"]
  worker --> pg[("PostgreSQL<br/>text, access rights")]
  worker --> qd[("Qdrant<br/>dense vectors")]
  question[Question] --> search["Dense + BM25<br/>rank fusion, reranking"]
  qd --> search
  pg -->|"access and version check"| search
  search --> llm["Language model"] --> answer["Answer with<br/>checked citations"]
```

![Rank and score of each passage in each stage](docs/retrieval-debugger.jpg)

## Measured results

Independent English retrieval rerun with 82 questions about 32 synthetic documents. Metrics use
the 68 answerable questions:

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|
| BM25 | 0.757 | 0.669 | 0.701 |
| Dense | 0.904 | 0.787 | 0.834 |
| Hybrid | 0.882 | 0.734 | 0.788 |
| BM25 + reranking | 0.853 | 0.836 | 0.841 |
| Dense + reranking | 0.912 | 0.878 | 0.896 |
| Hybrid + reranking (default) | 0.926 | 0.889 | 0.905 |

Dense ranks ahead of plain hybrid here. Hybrid with reranking has the highest point estimates.
The dataset is small and its documents informed tuning. [Confidence intervals, Turkish retrieval,
generation evaluation and reproduction commands](BENCHMARKS.md)

## Limitations

- The hosted OpenAI and Anthropic services were never called during development. Their adapters are
  tested against a local imitation of the protocols. The OpenAI-compatible one also worked with Ollama.
- Default retrieval models and stemming target English. Scanned PDFs need a separate OCR step.
- A valid citation number identifies a supplied passage. Check that the passage supports the claim.
  Small language models can miss citations, invent details, or refuse answerable questions.
- There is no password reset, two-factor authentication, single sign-on or audit log.
- The setup targets one host and has not been load tested.

[SECURITY.md](SECURITY.md) and [TASKS.md](TASKS.md) have the complete lists.

## Documentation

| File | Content |
|---|---|
| [PROJECT_GUIDE.md](PROJECT_GUIDE.md) | The concepts behind RAG, explained with this code, and interview questions |
| [Turkish beginner guide](docs/BASLANGIC.md) | Setup and five-minute demonstration |
| [AUDIT_REPORT.md](AUDIT_REPORT.md) | Independent verification and release decision |
| [DEVELOPMENT_REPORT.md](DEVELOPMENT_REPORT.md) | Changes and verification commands |
| [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) | Steps to prepare v0.1.0 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, data flows, decisions, failure behaviour |
| [BENCHMARKS.md](BENCHMARKS.md) | Method and results |
| [SECURITY.md](SECURITY.md) | Threats, controls, known gaps, deployment checklist |
| [PRD.md](PRD.md), [TASKS.md](TASKS.md) | Requirements, and their status with evidence |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development setup, tests, extension points |
| [CHANGELOG.md](CHANGELOG.md) | Versions |

The API describes itself at `/docs` in development mode.

## License

[MIT](LICENSE)
