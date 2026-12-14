"""Celery application configuration with Redis broker."""
from __future__ import annotations

from celery import Celery
from celery.signals import worker_ready
from dotenv import load_dotenv

from .config import get_settings
from .logging_config import get_logger

logger = get_logger(__name__)

load_dotenv()

_settings = get_settings()
REDIS_URL = _settings.redis_url

celery_app = Celery(
    "rag_app",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["RAG_app.core.celery_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,
    task_soft_time_limit=480,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=5,
    task_default_queue=_settings.celery_queue,
    task_default_rate_limit="2/m",
    task_default_retry_delay=30,
    task_max_retries=3,
    result_backend=REDIS_URL,
    result_expires=3600,
    result_extended=False,
    broker_connection_retry_on_startup=True,
    broker_connection_max_retries=10,
    broker_connection_timeout=30,
    broker_transport_options={"visibility_timeout": 7200},
)


@worker_ready.connect
def prewarm_docling_models(sender, **kwargs):
    """Pre-warm Docling models when the worker starts."""
    try:
        from .document_processor import get_document_processor

        get_document_processor().warmup()
        logger.info("docling_models_prewarmed")
    except Exception as exc:
        logger.warning("docling_prewarm_failed", error=str(exc))
