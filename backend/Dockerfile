# Build context: the repository root.
FROM python:3.12-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
# Dependencies change rarely, so they get their own layer.
RUN uv sync --frozen --no-dev --extra ml --no-install-project
COPY backend/src ./src
RUN uv sync --frozen --no-dev --extra ml --no-editable

FROM python:3.12-slim-trixie
RUN useradd --uid 10001 --create-home nexus \
    && install -d -o nexus -g nexus /data /models
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY eval/dataset ./eval/dataset
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models \
    HF_HUB_DISABLE_TELEMETRY=1 \
    NEXUS_DATA_DIR=/data \
    NEXUS_EVAL_DATASET_DIR=/app/eval/dataset
USER nexus
EXPOSE 8000
CMD ["uvicorn", "nexus_rag.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
