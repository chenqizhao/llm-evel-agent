"""Celery application configuration."""

import os

from celery import Celery

# Load settings from environment
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

# Create Celery app
celery_app = Celery(
    "llm_eval_worker",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=[
        "worker.tasks.run_tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Task execution
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Rate limiting
    task_default_rate_limit="100/m",
    # Retry settings
    task_default_retry_delay=60,
    task_max_retries=3,
    # Result settings
    result_expires=86400,  # 24 hours
    # Worker settings
    worker_prefetch_multiplier=1,
    worker_concurrency=4,
    # Task routes
    task_routes={
        "worker.tasks.run_tasks.start_run": {"queue": "runs"},
        "worker.tasks.run_tasks.execute_case": {"queue": "cases"},
        "worker.tasks.run_tasks.finalize_run": {"queue": "runs"},
    },
    # Default queue
    task_default_queue="default",
)

# Configure task rate limits
celery_app.conf.task_annotations = {
    "worker.tasks.run_tasks.execute_case": {
        "rate_limit": "50/m",  # Limit LLM API calls
    },
}
