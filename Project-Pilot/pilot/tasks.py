"""Celery background jobs for notifications and periodic project reporting."""

from datetime import timedelta

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from .models import Notification, Project, Task
from .services import generate_project_report, log_activity, notify


@shared_task
def scan_overdue_tasks():
    today = timezone.localdate()
    created = 0
    tasks = Task.objects.filter(
        due_date__lt=today, status__in=[Task.STATUS_TODO, Task.STATUS_IN_PROGRESS, Task.STATUS_REVIEW]
    ).select_related("assignee", "project", "organization")
    for task in tasks:
        if not task.assignee:
            continue
        exists = Notification.objects.filter(
            recipient=task.assignee,
            organization=task.organization,
            kind=Notification.KIND_DEADLINE,
            payload__task_id=task.id,
            created_at__date=today,
        ).exists()
        if exists:
            continue
        notify(
            task.assignee,
            task.organization,
            None,
            Notification.KIND_DEADLINE,
            "Task deadline passed",
            f"“{task.title}” was due on {task.due_date.isoformat()}.",
            f"/tasks/{task.id}/",
            {"task_id": task.id},
        )
        log_activity(
            task.organization,
            None,
            "flagged overdue task",
            f"Automated scan flagged “{task.title}” as overdue",
            project=task.project,
            task=task,
            metadata={"due_date": task.due_date.isoformat()},
        )
        created += 1
    return {"overdue_notifications_created": created}


@shared_task
def generate_weekly_project_reports():
    end = timezone.localdate()
    start = end - timedelta(days=7)
    generated = 0
    for project in Project.objects.filter(Q(status=Project.STATUS_ACTIVE) | Q(status=Project.STATUS_COMPLETED)):
        generate_project_report(project, start, end)
        generated += 1
    return {"reports_generated": generated}


@shared_task
def cleanup_stale_timers(max_age_hours: int = 24):
    cutoff = timezone.now() - timedelta(hours=max_age_hours)
    stopped = []
    from .models import TimeEntry

    for entry in TimeEntry.objects.filter(is_running=True, started_at__lt=cutoff):
        entry.stop()
        stopped.append(entry.id)
    return {"stale_timers_stopped": len(stopped)}
