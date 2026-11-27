"""Business services shared by web views, APIs, signals, and Celery tasks."""

from __future__ import annotations

import logging
import mimetypes
import re
from datetime import timedelta
from decimal import Decimal

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    MAX_ATTACHMENT_BYTES,
    AuditLog,
    Milestone,
    Notification,
    Organization,
    OrganizationMember,
    Project,
    ProjectMember,
    ProjectReport,
    Task,
    TaskActivity,
    TaskAttachment,
    TaskComment,
    TimeEntry,
)

logger = logging.getLogger(__name__)
MENTION_RE = re.compile(r"@([A-Za-z0-9_.-]{2,150})")
STATUS_LABELS = dict(Task.STATUSES)
PRIORITY_LABELS = dict(Task.PRIORITIES)


def board_group(project_id: int) -> str:
    return f"project_{project_id}_board"


def organization_group(organization_id: int) -> str:
    return f"org_{organization_id}"


def user_group(user_id: int) -> str:
    return f"user_{user_id}_notifications"


def broadcast(group: str, event_type: str, payload: dict) -> None:
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(layer.group_send)(group, {"type": event_type, "payload": payload})
    except Exception:
        logger.exception("Unable to broadcast WebSocket event %s to %s", event_type, group)


async def broadcast_async(group: str, event_type: str, payload: dict) -> None:
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        await layer.group_send(group, {"type": event_type, "payload": payload})
    except Exception:
        logger.exception("Unable to broadcast WebSocket event %s to %s", event_type, group)


def broadcast_board(project: Project, event_type: str = "board.update") -> None:
    broadcast(
        board_group(project.id),
        event_type,
        {
            "project_id": project.id,
            "board": serialize_board(project),
            "timestamp": timezone.now().isoformat(),
        },
    )


def serialize_board(project: Project) -> dict:
    tasks = list(
        project.tasks.select_related("assignee", "milestone")
        .prefetch_related("comments", "time_entries")
        .order_by("status", "position", "-created_at")
    )
    return {
        status: [
            {
                "id": task.id,
                "title": task.title,
                "description": task.description[:240],
                "status": task.status,
                "priority": task.priority,
                "priority_label": PRIORITY_LABELS.get(task.priority, task.priority),
                "assignee": task.assignee.username if task.assignee else None,
                "assignee_name": task.assignee.get_full_name() if task.assignee else "Unassigned",
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "is_overdue": task.is_overdue,
                "comment_count": task.comments.count(),
                "actual_hours": str(task.actual_hours),
                "position": task.position,
            }
            for task in tasks
            if task.status == status
        ]
        for status, _ in Task.STATUSES
    }


def audit(
    request,
    organization: Organization,
    action: str,
    entity_type: str,
    object_id: object | None = None,
    changes: dict | None = None,
) -> AuditLog:
    actor = getattr(request, "user", None)
    if actor is not None and not actor.is_authenticated:
        actor = None
    ip = None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0].strip()
    elif request.META.get("REMOTE_ADDR"):
        ip = request.META["REMOTE_ADDR"]
    return AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action=action,
        entity_type=entity_type,
        object_id=str(object_id or ""),
        changes=changes or {},
        ip_address=ip or None,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000],
    )


def log_activity(
    organization: Organization,
    actor,
    verb: str,
    description: str = "",
    project: Project | None = None,
    task: Task | None = None,
    metadata: dict | None = None,
    publish: bool = True,
) -> TaskActivity:
    activity = TaskActivity.objects.create(
        organization=organization,
        project=project,
        task=task,
        actor=actor if actor and actor.is_authenticated else None,
        verb=verb,
        description=description,
        metadata=metadata or {},
    )
    if publish:
        payload = {
            "id": activity.id,
            "verb": activity.verb,
            "description": activity.description,
            "actor": activity.actor.username if activity.actor else "System",
            "created_at": activity.created_at.isoformat(),
            "project_id": project.id if project else None,
            "task_id": task.id if task else None,
        }
        broadcast(organization_group(organization.id), "activity.update", payload)
    return activity


def notify(
    recipient,
    organization: Organization,
    actor,
    kind: str,
    title: str,
    body: str = "",
    link: str = "",
    payload: dict | None = None,
) -> Notification | None:
    if recipient is None or recipient == actor:
        return None
    notification = Notification.objects.create(
        recipient=recipient,
        organization=organization,
        actor=actor if actor and actor.is_authenticated else None,
        kind=kind,
        title=title[:200],
        body=body,
        link=link,
        payload=payload or {},
    )
    broadcast(
        user_group(recipient.id),
        "notification.new",
        {
            "id": notification.id,
            "title": notification.title,
            "body": notification.body,
            "link": notification.link,
            "created_at": notification.created_at.isoformat(),
            "unread_count": recipient.notifications.filter(read_at__isnull=True).count(),
        },
    )
    return notification


def extract_mentions(body: str, organization: Organization):
    usernames = {match.lower() for match in MENTION_RE.findall(body or "")}
    if not usernames:
        return []
    memberships = OrganizationMember.objects.filter(organization=organization).select_related("user")
    return [membership.user for membership in memberships if membership.user.username.lower() in usernames]


def notify_mentions(comment: TaskComment) -> list[Notification]:
    task = comment.task
    recipients = extract_mentions(comment.body, task.organization)
    created = []
    for recipient in recipients:
        notification = notify(
            recipient,
            task.organization,
            comment.author,
            Notification.KIND_MENTION,
            f"{comment.author} mentioned you in {task.title}",
            comment.body[:500],
            f"/tasks/{task.id}/",
            {"task_id": task.id, "comment_id": comment.id},
        )
        if notification:
            created.append(notification)
    return created


@transaction.atomic
def move_task(task: Task, status: str, position: int, actor) -> Task:
    if status not in dict(Task.STATUSES):
        raise ValueError("Invalid task status")
    previous_status = task.status
    task.status = status
    task.position = max(0, int(position or 0))
    if status == Task.STATUS_COMPLETED and not task.completed_at:
        task.completed_at = timezone.now()
    elif status != Task.STATUS_COMPLETED:
        task.completed_at = None
    task.save()
    if previous_status != status:
        log_activity(
            task.organization,
            actor,
            "moved task",
            f"Moved “{task.title}” from {STATUS_LABELS[previous_status]} to {STATUS_LABELS[status]}",
            project=task.project,
            task=task,
            metadata={"from": previous_status, "to": status},
        )
        if task.assignee:
            notify(
                task.assignee,
                task.organization,
                actor,
                Notification.KIND_TASK_MOVED,
                f"Task moved to {STATUS_LABELS[status]}",
                task.title,
                f"/tasks/{task.id}/",
                {"task_id": task.id, "status": status},
            )
    broadcast_board(task.project)
    return task


@transaction.atomic
def start_timer(task: Task, user, description: str = "") -> TimeEntry:
    running = TimeEntry.objects.filter(user=user, is_running=True).first()
    if running:
        raise ValueError("Stop the active timer before starting another one.")
    entry = TimeEntry.objects.create(task=task, user=user, description=description[:500], is_running=True)
    log_activity(
        task.organization,
        user,
        "started timer",
        f"Started tracking time on “{task.title}”",
        project=task.project,
        task=task,
        metadata={"time_entry_id": entry.id},
    )
    return entry


@transaction.atomic
def stop_timer(user) -> TimeEntry | None:
    entry = TimeEntry.objects.filter(user=user, is_running=True).first()
    if not entry:
        return None
    entry.stop()
    log_activity(
        entry.task.organization,
        user,
        "stopped timer",
        f"Logged {entry.duration} on “{entry.task.title}”",
        project=entry.task.project,
        task=entry.task,
        metadata={"time_entry_id": entry.id, "seconds": entry.duration_seconds},
    )
    return entry


def create_attachment(task: Task, uploader, uploaded_file) -> TaskAttachment:
    filename = uploaded_file.name.replace("\\", "/").rsplit("/", 1)[-1]
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValueError("Unsupported file type.")
    if uploaded_file.size > MAX_ATTACHMENT_BYTES:
        raise ValueError("Files must be 5 MB or smaller.")
    attachment = TaskAttachment(
        task=task,
        uploader=uploader,
        file=uploaded_file,
        original_name=filename[:255],
        content_type=mimetypes.guess_type(filename)[0] or "application/octet-stream",
        size_bytes=uploaded_file.size,
    )
    attachment.full_clean()
    attachment.save()
    log_activity(
        task.organization,
        uploader,
        "attached file",
        f"Attached {attachment.original_name} to “{task.title}”",
        project=task.project,
        task=task,
        metadata={"attachment_id": attachment.id},
    )
    return attachment


def overview(organization: Organization, project: Project | None = None) -> dict:
    projects = organization.projects.select_related("manager", "workspace")
    tasks = Task.objects.filter(organization=organization).select_related("assignee", "project")
    milestones = Milestone.objects.filter(project__organization=organization)
    if project:
        projects = projects.filter(id=project.id)
        tasks = tasks.filter(project=project)
        milestones = milestones.filter(project=project)

    today = timezone.localdate()
    total_tasks = tasks.count()
    completed_tasks = tasks.filter(status=Task.STATUS_COMPLETED).count()
    open_tasks = tasks.exclude(status=Task.STATUS_COMPLETED)

    workload = []
    for member in (
        OrganizationMember.objects.filter(organization=organization).select_related("user").order_by("user__username")
    ):
        assigned = tasks.filter(assignee=member.user)
        workload.append(
            {
                "user_id": member.user_id,
                "username": member.user.username,
                "name": member.user.get_full_name(),
                "role": member.role,
                "open_tasks": assigned.exclude(status=Task.STATUS_COMPLETED).count(),
                "completed_tasks": assigned.filter(status=Task.STATUS_COMPLETED).count(),
                "estimated_hours": float(assigned.aggregate(total=Sum("estimate_hours"))["total"] or 0),
                "logged_hours": round(
                    float(
                        assigned.filter(time_entries__ended_at__isnull=False).aggregate(
                            total=Sum("time_entries__duration_seconds")
                        )["total"]
                        or 0
                    )
                    / 3600,
                    2,
                ),
            }
        )

    project_progress = [
        {
            "id": item.id,
            "name": item.name,
            "code": item.code,
            "status": item.status,
            "progress": item.progress,
            "total_tasks": item.tasks.count(),
            "completed_tasks": item.tasks.filter(status=Task.STATUS_COMPLETED).count(),
            "end_date": item.end_date.isoformat() if item.end_date else None,
            "is_overdue": item.is_overdue,
        }
        for item in projects
    ]

    priority_breakdown = [
        {"priority": label, "count": tasks.filter(priority=value).count()} for value, label in Task.PRIORITIES
    ]
    status_breakdown = [
        {"status": label, "count": tasks.filter(status=value).count()} for value, label in Task.STATUSES
    ]

    return {
        "generated_at": timezone.now().isoformat(),
        "organization_id": organization.id,
        "project_id": project.id if project else None,
        "total_projects": projects.count(),
        "active_projects": projects.filter(status=Project.STATUS_ACTIVE).count(),
        "completed_projects": projects.filter(status=Project.STATUS_COMPLETED).count(),
        "planning_projects": projects.filter(status=Project.STATUS_PLANNING).count(),
        "on_hold_projects": projects.filter(status=Project.STATUS_ON_HOLD).count(),
        "overdue_projects": sum(1 for item in projects if item.is_overdue),
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "open_tasks": open_tasks.count(),
        "overdue_tasks": open_tasks.filter(due_date__lt=today).count(),
        "due_today_tasks": open_tasks.filter(due_date=today).count(),
        "completion_rate": round(completed_tasks * 100 / total_tasks, 1) if total_tasks else 0.0,
        "team_members": len(workload),
        "team_workload": workload,
        "project_progress": project_progress,
        "priority_breakdown": priority_breakdown,
        "status_breakdown": status_breakdown,
        "total_milestones": len(milestones),
    }


def assistant_insights(project: Project) -> dict:
    """Deterministic, evidence-based predictions. No external AI service is required."""
    tasks = list(project.tasks.select_related("assignee").prefetch_related("comments", "time_entries"))
    open_tasks = [task for task in tasks if task.status != Task.STATUS_COMPLETED]
    today = timezone.localdate()
    predictions = []

    overdue = [task for task in open_tasks if task.is_overdue]
    if overdue:
        predictions.append(
            {
                "label": "Prediction",
                "kind": "overdue",
                "title": f"{len(overdue)} task(s) are already overdue",
                "detail": "These tasks are past their recorded deadline and still open: "
                + ", ".join(task.title for task in overdue[:6])
                + ("…" if len(overdue) > 6 else ""),
                "confidence": 1.0,
                "evidence": "due_date < today and status != completed",
                "severity": "high",
            }
        )

    scored = []
    for task in open_tasks:
        score = {"urgent": 4, "high": 3, "medium": 2, "low": 1}.get(task.priority, 2)
        if task.due_date:
            days = (task.due_date - today).days
            if days < 0:
                score += 5
            elif days <= 2:
                score += 4
            elif days <= 7:
                score += 2
        age = (timezone.localdate() - task.created_at.date()).days
        if age > 14:
            score += 2
        if task.comments.count() >= 3:
            score += 1
        if task.status == Task.STATUS_IN_PROGRESS:
            score += 1
        scored.append((score, task))
    recommendations = [
        {
            "label": "Prediction",
            "kind": "priority",
            "title": task.title,
            "recommended_priority": "urgent" if score >= 8 else "high" if score >= 6 else "medium",
            "current_priority": task.priority,
            "confidence": round(min(0.92, 0.52 + score * 0.05), 2),
            "evidence": f"priority signal score {score} from deadline, age, discussion volume, and workflow state",
        }
        for score, task in sorted(scored, key=lambda pair: pair[0], reverse=True)[:5]
        if score >= 6 and task.priority != ("urgent" if score >= 8 else "high")
    ]

    completion_rate = overview(project.organization, project)["completion_rate"]
    remaining = len(open_tasks)
    if project.end_date:
        days_left = (project.end_date - today).days
        capacity = max(1, project.project_members.count()) * max(1, days_left) * 6
        demand = int(sum(float(task.estimate_hours or 0) for task in open_tasks))
        if days_left < 0:
            risk, severity, confidence = "High — target date has passed", "high", 1.0
        elif remaining and days_left < remaining / max(1, project.project_members.count()):
            risk, severity, confidence = "High", "high", 0.86
        elif demand > capacity:
            risk, severity, confidence = "Elevated", "medium", 0.74
        elif completion_rate >= 70 or days_left > remaining * 2:
            risk, severity, confidence = "Low", "low", 0.68
        else:
            risk, severity, confidence = "Moderate", "medium", 0.62
        schedule = {
            "label": "Prediction",
            "kind": "schedule_risk",
            "title": f"Prediction: Schedule risk — {risk}",
            "detail": f"{remaining} open task(s), {completion_rate}% complete, "
            f"{days_left} day(s) until the target date, "
            f"about {demand}h estimated demand versus an indicative {capacity}h team capacity.",
            "confidence": confidence,
            "confidence_note": "Capacity assumes 6 productive hours per active member per day and is an estimate.",
            "evidence": "end_date, open task count, completion rate, estimated hours, and project membership",
            "severity": severity,
        }
    else:
        schedule = {
            "label": "Prediction",
            "kind": "schedule_risk",
            "title": "Schedule risk cannot be predicted",
            "detail": "Set an end date on the project to enable schedule-risk estimation.",
            "confidence": 0.0,
            "evidence": "project.end_date",
            "severity": "info",
        }

    by_assignee: dict[int, list[Task]] = {}
    for task in open_tasks:
        if task.assignee_id:
            by_assignee.setdefault(task.assignee_id, []).append(task)
    loads = [
        {
            "user": items[0].assignee.get_full_name(),
            "open_tasks": len(items),
            "estimated_hours": float(sum(Decimal(str(task.estimate_hours or 0)) for task in items)),
            "task_ids": [task.id for task in items],
        }
        for items in by_assignee.values()
        if items
    ]
    loads.sort(key=lambda item: item["open_tasks"], reverse=True)
    reallocation = []
    if len(loads) >= 2 and loads[0]["open_tasks"] - loads[-1]["open_tasks"] >= 3:
        reallocation.append(
            {
                "label": "Prediction",
                "kind": "resource_allocation",
                "title": "Rebalance workload",
                "detail": f"{loads[0]['user']} carries {loads[0]['open_tasks']} open tasks versus "
                f"{loads[-1]['open_tasks']} for {loads[-1]['user']}. "
                "Consider moving one task after reviewing skill fit.",
                "confidence": 0.7,
                "severity": "medium",
            }
        )
    unassigned = [task for task in open_tasks if not task.assignee]
    if unassigned:
        reallocation.append(
            {
                "label": "Prediction",
                "kind": "resource_allocation",
                "title": f"{len(unassigned)} open task(s) have no assignee",
                "detail": "Assigning an owner is likely to reduce delivery ambiguity: "
                + ", ".join(task.title for task in unassigned[:5]),
                "confidence": 0.85,
                "severity": "medium",
            }
        )

    recent_cutoff = timezone.now() - timedelta(days=14)
    recent_activity = project.activities.filter(created_at__gte=recent_cutoff).count()
    recent_comments = TaskComment.objects.filter(task__project=project, created_at__gte=recent_cutoff).count()
    summary = {
        "label": "Prediction",
        "kind": "activity_summary",
        "title": "Project activity summary",
        "detail": f"{recent_activity} recorded activity event(s) and {recent_comments} comment(s) in the last 14 days. "
        f"{len(open_tasks)} task(s) remain open and {completion_rate}% of all tasks are complete.",
        "confidence": 1.0,
        "severity": "info",
    }

    return {
        "project": {"id": project.id, "name": project.name, "code": project.code},
        "generated_at": timezone.now().isoformat(),
        "model": "evidence-based heuristics",
        "disclaimer": "All recommendations below are predictions derived from stored project data, not guarantees. "
        "Capacity assumptions are estimates and should be reviewed by a project manager.",
        "predictions": predictions,
        "priority_recommendations": recommendations,
        "schedule_risk": schedule,
        "resource_recommendations": reallocation,
        "activity_summary": summary,
        "workload": loads,
        "data_points": {
            "tasks": len(tasks),
            "open_tasks": len(open_tasks),
            "overdue_tasks": len(overdue),
            "project_members": project.project_members.count(),
            "activity_events": recent_activity,
        },
    }


def generate_project_report(project: Project, period_start, period_end, generated_by=None) -> ProjectReport:
    metrics = overview(project.organization, project)
    title = f"Weekly report — {project.code} — {period_end.isoformat()}"
    report, _ = ProjectReport.objects.update_or_create(
        project=project,
        period_start=period_start,
        period_end=period_end,
        defaults={
            "title": title,
            "generated_by": generated_by,
            "metrics": metrics,
            "summary": (
                f"{metrics['completed_tasks']}/{metrics['total_tasks']} tasks complete "
                f"({metrics['completion_rate']}%); {metrics['overdue_tasks']} overdue; "
                f"{metrics['active_projects']} active project(s)."
            ),
        },
    )
    return report


def create_project(project: Project, actor, members: list | None = None) -> Project:
    with transaction.atomic():
        ProjectMember.objects.get_or_create(project=project, user=actor, defaults={"role": ProjectMember.ROLE_MANAGER})
        for user in members or []:
            if user != actor:
                ProjectMember.objects.get_or_create(
                    project=project, user=user, defaults={"role": ProjectMember.ROLE_CONTRIBUTOR}
                )
        log_activity(
            project.organization,
            actor,
            "created project",
            f"Created project {project.code} — {project.name}",
            project=project,
        )
    return project
