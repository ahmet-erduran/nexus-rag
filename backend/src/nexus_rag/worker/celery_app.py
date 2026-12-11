"""Celery application."""

from celery import Celery
from celery.signals import setup_logging

from nexus_rag.config import get_settings
from nexus_rag.logging import configure_logging

settings = get_settings()

celery_app = Celery("nexus", broker=settings.redis_url or None, include=["nexus_rag.worker.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    # Outcomes are stored on documents and runs, so no result backend is needed.
    task_ignore_result=True,
    # Acknowledge after completion: a killed worker's task is delivered again. Tasks are
    # idempotent, so a second delivery is harmless.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=1500,
    task_time_limit=1800,
    # Must exceed the time limit, or Redis hands a running task to another worker.
    broker_transport_options={"visibility_timeout": 3600},
    broker_connection_retry_on_startup=True,
    # Fail fast when publishing from a web request.
    task_publish_retry_policy={"max_retries": 2, "interval_start": 0.1, "interval_max": 0.5},
    worker_max_tasks_per_child=200,
)


@setup_logging.connect
def _configure_logging(**_kwargs: object) -> None:
    configure_logging(settings.log_level, settings.log_json)
