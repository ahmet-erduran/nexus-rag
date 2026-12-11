# Contributing

## Set up

You need [uv](https://docs.astral.sh/uv/), Node.js 24 and, for some tests, Docker.

```bash
cd backend
uv sync              # without PyTorch, enough for the offline tests
uv sync --extra ml   # with Sentence Transformers, to run the real models

cd ../frontend
npm ci
```

## Run in development

```bash
docker compose -f docker-compose.test.yml up -d --wait   # PostgreSQL, Qdrant, Redis on 1xxxx ports

cd backend
export NEXUS_DATABASE_URL=postgresql+asyncpg://nexus:nexus-test@127.0.0.1:15432/nexus_test
export NEXUS_QDRANT_URL=http://127.0.0.1:16333
export NEXUS_JOB_BACKEND=inline
uv run alembic upgrade head
uv run uvicorn nexus_rag.api.app:create_app --factory --reload

cd ../frontend
npm run dev   # http://localhost:5173, forwards /api to port 8000
```

## Check your change

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

cd ../frontend
npm run lint && npm test && npm run build
```

The default test run needs no network, services or models. To run the same tests against the real
databases, start `docker-compose.test.yml` and set the three `NEXUS_TEST_*` variables that are
listed in [ci.yml](.github/workflows/ci.yml). The tests delete all data in those databases.

To check a running deployment from end to end:

```bash
python scripts/smoke_test.py http://127.0.0.1:8080
```

## Rules

- **Access control:** every new endpoint that returns data of a knowledge base uses `authorize` or
  `authorize_document`, and gets a case in `test_every_endpoint_denies_a_stranger`.
- **Database:** every model change comes with an Alembic migration. CI runs `alembic check`.
- **Retrieval or chunking changes:** run `eval/run_benchmarks.sh` before and after, and report both
  results with their confidence intervals. Never edit result files by hand.
- **Dataset:** change `eval/generate_dataset.py`, not the generated files. Every answerable question
  needs a verbatim quote from its document.
- **Prompts:** keep retrieved text out of the system prompt.
- **Tests** describe behaviour. A bug fix starts with a test that fails.

## Extend

| To add | Implement | Register in |
|---|---|---|
| A file format | A parser function | `ingestion/parsers.py`, `ingestion/validation.py` |
| A chunking strategy | A splitter | `ingestion/chunking.py` |
| A model provider | `LLMProvider` | `generation/providers/__init__.py` |
| An embedding backend | `Embedder` | `create_embedder` in `embeddings/base.py` |
| A file store | `FileStorage` | `container.py` |
