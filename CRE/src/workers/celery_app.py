from urllib.parse import urlparse, urlunparse
from celery import Celery
from src.core.config import settings


def _derive_result_backend_url(broker_url: str) -> str:
    parsed = urlparse(broker_url)
    if parsed.scheme in ("redis", "rediss") and parsed.path in ("", "/", "/0"):
        return urlunparse(parsed._replace(path="/1"))
    return broker_url


redis_backend = _derive_result_backend_url(settings.REDIS_URL)

celery_app = Celery(
    "cortex-service-worker",
    broker=settings.REDIS_URL,
    backend=redis_backend,
    include=["src.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_default_queue="telemetry_processing",
    task_routes={
        "process_telemetry_task": {"queue": "telemetry_processing"},
        "src.workers.tasks.*": {"queue": "telemetry_processing"},
    },
    task_track_started=True,
    task_time_limit=300,  # 5 minutes maximum execution limit
    broker_connection_retry=False,
    broker_connection_max_retries=0,
    broker_transport_options={
        "socket_connect_timeout": 0.5,
        "socket_timeout": 0.5,
        "retry_on_timeout": False,
        "max_retries": 0,
    },
    result_backend_transport_options={
        "socket_connect_timeout": 0.5,
        "socket_timeout": 0.5,
        "retry_on_timeout": False,
        "retry_policy": {
            "max_retries": 0,
            "interval_start": 0,
            "interval_step": 0,
            "interval_max": 0,
        },
    },
    redis_retry_on_timeout=False,
)
