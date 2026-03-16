"""
apps/worker/celery_app.py
Celery configuration — 4 task queues with auto-scheduling.
"""

from celery import Celery
from config.settings import settings

celery_app = Celery(
    "propai",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "apps.worker.tasks.satellite_tasks",
        "apps.worker.tasks.audit_tasks",
        "apps.worker.tasks.report_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "apps.worker.tasks.satellite_tasks.*": {"queue": "satellite"},
        "apps.worker.tasks.audit_tasks.*":     {"queue": "audit"},
        "apps.worker.tasks.report_tasks.*":    {"queue": "reports"},
    },
    beat_schedule={
        "kharif-survey": {
            "task":     "apps.worker.tasks.satellite_tasks.trigger_season_survey",
            "schedule": "0 6 1 9 *",   # Sep 1 at 6am IST
            "args":     ["kharif"],
        },
        "rabi-survey": {
            "task":     "apps.worker.tasks.satellite_tasks.trigger_season_survey",
            "schedule": "0 6 15 1 *",  # Jan 15 at 6am IST
            "args":     ["rabi"],
        },
    },
)
