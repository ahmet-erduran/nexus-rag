"""Usage statistics, evaluation runs and system information."""

import uuid
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from sqlalchemy import Integer, Row, case, cast, func, select

from nexus_rag import __version__
from nexus_rag.api.deps import ContainerDep, SessionDep, UserId
from nexus_rag.api.schemas import (
    EvaluationCreate,
    EvaluationDetail,
    EvaluationResponse,
    SystemResponse,
    UsageByDay,
    UsageByModel,
    UsageResponse,
    UsageTotals,
)
from nexus_rag.db.base import utcnow
from nexus_rag.db.models import EvaluationRun, RunStatus, UsageEvent
from nexus_rag.errors import ConflictError, NotFoundError
from nexus_rag.ingestion.validation import EXTENSIONS
from nexus_rag.logging import get_logger

log = get_logger(__name__)
router = APIRouter()

_AGGREGATES = (
    func.count().label("questions"),
    func.coalesce(func.sum(cast(UsageEvent.refused, Integer)), 0).label("refused"),
    func.coalesce(func.sum(UsageEvent.input_tokens), 0).label("input_tokens"),
    func.coalesce(func.sum(UsageEvent.output_tokens), 0).label("output_tokens"),
    func.coalesce(func.sum(UsageEvent.cost_usd), 0.0).label("cost_usd"),
    func.coalesce(func.sum(case((UsageEvent.cost_usd.is_(None), 1), else_=0)), 0).label(
        "unpriced_questions"
    ),
    func.coalesce(func.avg(UsageEvent.retrieval_ms), 0.0).label("avg_retrieval_ms"),
    func.coalesce(func.avg(UsageEvent.generation_ms), 0.0).label("avg_generation_ms"),
)


def _fields(row: Row[Any]) -> dict[str, Any]:
    return dict(row._mapping)


@router.get("/usage", tags=["usage"])
async def usage(
    user_id: UserId, session: SessionDep, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> UsageResponse:
    """The caller's own usage. Days are UTC."""
    window = (
        UsageEvent.user_id == user_id,
        UsageEvent.created_at >= utcnow() - timedelta(days=days),
    )
    day = func.date(UsageEvent.created_at)
    totals = (await session.execute(select(*_AGGREGATES).where(*window))).one()
    by_model = await session.execute(
        select(UsageEvent.provider, UsageEvent.model, *_AGGREGATES)
        .where(*window)
        .group_by(UsageEvent.provider, UsageEvent.model)
        .order_by(func.count().desc())
    )
    by_day = await session.execute(
        select(day.label("day"), *_AGGREGATES[:1], *_AGGREGATES[2:4])
        .where(*window)
        .group_by(day)
        .order_by(day)
    )
    return UsageResponse(
        days=days,
        totals=UsageTotals.model_validate(_fields(totals)),
        by_model=[UsageByModel.model_validate(_fields(row)) for row in by_model],
        by_day=[UsageByDay.model_validate({**_fields(row), "day": str(row.day)}) for row in by_day],
    )


@router.post("/evaluations", status_code=status.HTTP_202_ACCEPTED, tags=["evaluation"])
async def start_evaluation(
    body: EvaluationCreate, user_id: UserId, session: SessionDep, container: ContainerDep
) -> EvaluationResponse:
    """Evaluate retrieval strategies on the bundled dataset in the background."""
    active = await session.scalar(
        select(func.count()).where(
            EvaluationRun.user_id == user_id,
            EvaluationRun.status.in_([RunStatus.PENDING, RunStatus.RUNNING]),
            # A run abandoned by a crashed worker must not block new ones forever.
            EvaluationRun.created_at > utcnow() - timedelta(hours=1),
        )
    )
    if active:
        raise ConflictError("An evaluation is already running")
    run = EvaluationRun(user_id=user_id, config=body.model_dump(mode="json"))
    session.add(run)
    await session.commit()
    response = EvaluationResponse.model_validate(run)
    try:
        await container.jobs.evaluate(run.id)
    except Exception as exc:
        log.exception("evaluation_not_queued", run_id=str(run.id))
        run.status = RunStatus.FAILED
        run.error = "The processing queue is unavailable"
        await session.commit()
        raise ConflictError("The processing queue is unavailable. Try again later") from exc
    return response


@router.get("/evaluations", tags=["evaluation"])
async def list_evaluations(user_id: UserId, session: SessionDep) -> list[EvaluationResponse]:
    rows = await session.scalars(
        select(EvaluationRun)
        .where(EvaluationRun.user_id == user_id)
        .order_by(EvaluationRun.created_at.desc())
        .limit(50)
    )
    return [EvaluationResponse.model_validate(row) for row in rows]


@router.get("/evaluations/{run_id}", tags=["evaluation"])
async def get_evaluation(
    run_id: uuid.UUID, user_id: UserId, session: SessionDep
) -> EvaluationDetail:
    run = await session.scalar(
        select(EvaluationRun).where(EvaluationRun.id == run_id, EvaluationRun.user_id == user_id)
    )
    if run is None:
        raise NotFoundError("Evaluation not found")
    return EvaluationDetail.model_validate(run)


@router.get("/system", tags=["system"])
async def system(container: ContainerDep) -> SystemResponse:
    """Public facts the web application needs before and after login."""
    settings = container.settings
    return SystemResponse(
        version=__version__,
        embedding_model=container.embedder.model_name,
        reranker_model=container.reranker.model_name,
        allow_registration=settings.allow_registration,
        max_upload_bytes=settings.max_upload_bytes,
        accepted_extensions=sorted(EXTENSIONS),
    )
