"""FastAPI application factory."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from nexus_rag import __version__
from nexus_rag.api.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from nexus_rag.api.routers import auth, chat, documents, insights, knowledge_bases, model_configs
from nexus_rag.config import Settings, get_settings
from nexus_rag.container import Container, build_container
from nexus_rag.errors import NexusError
from nexus_rag.logging import configure_logging, get_logger

log = get_logger(__name__)
# Multipart framing around the file itself.
MULTIPART_OVERHEAD = 64 * 1024


def _error(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}}, status_code=status, headers=headers
    )


async def _handle_domain_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, NexusError)  # noqa: S101 - guaranteed by registration
    if exc.status_code >= 500:
        log.error("request_failed", code=exc.code, error=exc.message, exc_info=exc)
    return _error(exc.status_code, exc.code, exc.message, exc.headers)


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - guaranteed by registration
    # Rejected input is not echoed back: it may contain a password.
    problems = [
        f"{'.'.join(str(part) for part in error['loc'][1:]) or 'request'}: {error['msg']}"
        for error in exc.errors()
    ]
    return _error(422, "validation_failed", "; ".join(problems))


async def _handle_http_error(_: Request, exc: Exception) -> JSONResponse:
    """Framework errors, such as unknown routes, in the same format as our own."""
    assert isinstance(exc, HTTPException)  # noqa: S101 - guaranteed by registration
    headers = dict(exc.headers) if exc.headers else None
    return _error(exc.status_code, "http_error", str(exc.detail), headers)


async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_error", exc_info=exc)
    return _error(500, "internal_error", "Something went wrong")


health = APIRouter(prefix="/health", tags=["system"])


@health.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@health.get("/ready")
async def ready(request: Request) -> JSONResponse:
    """Check dependencies. Reports only up or down, because it is unauthenticated."""
    container: Container = request.app.state.container
    checks: dict[str, str] = {}

    async def database() -> None:
        async with container.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def qdrant() -> None:
        await container.qdrant.get_collections()

    probes = {"database": database, "qdrant": qdrant}
    if (redis := container.redis) is not None:

        async def ping() -> None:
            await redis.execute_command("PING")  # type: ignore[no-untyped-call]

        probes["redis"] = ping
    for name, probe in probes.items():
        try:
            await probe()
            checks[name] = "up"
        except Exception as exc:
            log.warning("dependency_down", dependency=name, error=repr(exc))
            checks[name] = "down"
    healthy = all(state == "up" for state in checks.values())
    return JSONResponse(
        {"status": "ok" if healthy else "degraded", "checks": checks},
        status_code=200 if healthy else 503,
    )


async def _preload(container: Container) -> None:
    """Runs in the background: a slow download must not keep the API from starting."""
    if not container.settings.preload_models:
        return
    try:
        await container.embedder.embed_query("warm up")
        await container.reranker.score("warm up", ["warm up"])
        log.info("models_loaded")
    except Exception:
        # The first question tries again and reports the problem to the user.
        log.exception("model_preload_failed")


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    """Create the application. Tests pass their own settings or container."""
    settings = settings or (container.settings if container else get_settings())
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.container = container or build_container(settings)
        warm_up = asyncio.create_task(_preload(app.state.container))
        try:
            yield
        finally:
            warm_up.cancel()
            await app.state.container.close()

    production = settings.environment == "production"
    app = FastAPI(
        title="Nexus RAG",
        version=__version__,
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )
    app.add_exception_handler(NexusError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(HTTPException, _handle_http_error)
    app.add_exception_handler(Exception, _handle_unexpected)

    # The middleware added last runs first.
    app.add_middleware(
        BodySizeLimitMiddleware, max_bytes=settings.max_upload_bytes + MULTIPART_OVERHEAD
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )
    if settings.allowed_hosts != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(RequestContextMiddleware)

    api = APIRouter(prefix="/api/v1")
    for module in (auth, knowledge_bases, documents, chat, model_configs, insights):
        api.include_router(module.router)
    app.include_router(api)
    app.include_router(health)
    return app
