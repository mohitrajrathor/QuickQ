from celery import Celery
from celery.signals import worker_init, worker_process_init

from app.core.config import settings
from app.core.logging_config import configure_logging

celery_app = Celery(
    "quickq_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.ingest_task", "app.tasks.eval_task"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=30 * 60,
    task_soft_time_limit=25 * 60,
    result_expires=24 * 3600,
    broker_connection_retry_on_startup=True,
    # Fail fast when publishing from the API so the request can fall back to in-process work.
    task_publish_retry_policy={"max_retries": 2, "interval_start": 0, "interval_step": 0.2, "interval_max": 0.5},
    # visibility_timeout must exceed the longest task time limit (run_eval: 4 h), otherwise Redis
    # redelivers still-running acks_late tasks after the 1 h default and they run twice.
    broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 5, "visibility_timeout": 5 * 3600},
    worker_hijack_root_logger=False,
)


def _prepare_worker_process(**_: object) -> None:
    # Each task runs its own event loop (asyncio.run), so pooled DB connections cannot be reused.
    from app.core import database

    configure_logging()
    database.use_null_pool()


worker_init.connect(_prepare_worker_process, weak=False)
worker_process_init.connect(_prepare_worker_process, weak=False)
