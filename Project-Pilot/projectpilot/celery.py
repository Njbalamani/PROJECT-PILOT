"""Celery application for ProjectPilot."""

from celery import Celery

app = Celery("projectpilot")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(["pilot"])
