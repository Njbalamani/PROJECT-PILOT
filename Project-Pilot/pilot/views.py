"""Server-rendered web views for the ProjectPilot interface."""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Sum
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    AttachmentForm,
    CommentForm,
    MilestoneForm,
    OrganizationForm,
    ProjectForm,
    SignInForm,
    SignUpForm,
    TaskForm,
    TeamForm,
    TimeEntryForm,
    WorkspaceForm,
)
from .models import (
    Milestone,
    Organization,
    OrganizationMember,
    Project,
    ProjectMember,
    ProjectReport,
    Task,
    TaskAttachment,
    TaskComment,
    Team,
    TimeEntry,
)
from .permissions import (
    can_edit_task,
    can_manage_organization,
    can_manage_project,
    can_view_project,
    project_role,
)
from .services import (
    assistant_insights,
    audit,
    board_group,
    create_attachment,
    log_activity,
    move_task,
    overview,
    serialize_board,
    start_timer,
    stop_timer,
)
from .utils import parse_id, safe_next_url


def health(request):
    try:
        connection.ensure_connection()
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "available"})


def robots(request):
    lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /api/docs/",
        "Disallow: /admin/",
        "Disallow: /api/",
        "Disallow: /static/",
        "Disallow: /media/",
        "Disallow: /ws/",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "pilot/home.html")


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            authenticated = authenticate(
                request,
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password1"],
            )
            if authenticated:
                login(request, authenticated)
            organization = Organization.objects.filter(memberships__user=user).first()
            if organization:
                request.session["active_organization_id"] = organization.id
            messages.success(request, "Your organization is ready.")
            return redirect("dashboard")
    else:
        form = SignUpForm()
    return render(request, "pilot/signup.html", {"form": form})


def signin(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = SignInForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_short_name()}.")
            return redirect(safe_next_url(request, request.POST.get("next") or request.GET.get("next")))
    else:
        form = SignInForm(request)
    return render(request, "pilot/login.html", {"form": form})


@login_required
def signout(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("login")


def forbidden(request, message="You do not have permission to perform this action."):
    messages.error(request, message)
    return render(request, "pilot/403.html", {"message": message}, status=403)


@login_required
def dashboard(request):
    organization = request.organization
    projects = organization.projects.select_related("manager", "workspace").prefetch_related("tasks")[:12]
    activities = organization.activities.select_related("actor", "project", "task")[:12]
    running_timer = TimeEntry.objects.filter(user=request.user, is_running=True).first()
    context = {
        "metrics": overview(organization),
        "projects": projects,
        "activities": activities,
        "running_timer": running_timer,
        "milestones": Milestone.objects.filter(project__organization=organization, status=Milestone.STATUS_PENDING)
        .select_related("project")
        .order_by("due_date")[:8],
        "notifications": request.user.notifications.filter(read_at__isnull=True)[:8],
    }
    return render(request, "pilot/dashboard.html", context)


@login_required
def organization_list(request):
    organizations = Organization.objects.filter(memberships__user=request.user).distinct()
    return render(request, "pilot/organization_list.html", {"organizations": organizations})


@login_required
def organization_create(request):
    if request.method == "POST":
        form = OrganizationForm(request.POST)
        if form.is_valid():
            organization = form.save(commit=False)
            organization.owner = request.user
            organization.save()
            OrganizationMember.objects.create(
                organization=organization, user=request.user, role=OrganizationMember.ROLE_OWNER
            )
            request.session["active_organization_id"] = organization.id
            audit(request, organization, "organization.created", "Organization", organization.id)
            messages.success(request, f"Created {organization.name}.")
            return redirect("organization-detail", pk=organization.pk)
    else:
        form = OrganizationForm()
    return render(request, "pilot/organization_form.html", {"form": form})


@login_required
def organization_detail(request, pk):
    organization = get_object_or_404(Organization, pk=pk, memberships__user=request.user)
    workspace_form = WorkspaceForm(request.POST or None)
    team_form = TeamForm(organization, request.POST or None)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "workspace" and workspace_form.is_valid():
            workspace = workspace_form.save(commit=False)
            workspace.organization = organization
            workspace.created_by = request.user
            workspace.save()
            audit(request, organization, "workspace.created", "Workspace", workspace.id)
            messages.success(request, "Workspace created.")
            return redirect("organization-detail", pk=pk)
        if action == "team" and team_form.is_valid():
            team = team_form.save()
            audit(request, organization, "team.created", "Team", team.id)
            messages.success(request, "Team created.")
            return redirect("organization-detail", pk=pk)
        messages.error(request, "Please correct the form errors.")
    context = {
        "current_organization": organization,
        "workspaces": organization.workspaces.all(),
        "teams": Team.objects.filter(workspace__organization=organization)
        .select_related("workspace", "lead")
        .prefetch_related("members"),
        "members": organization.memberships.select_related("user"),
        "projects": organization.projects.all(),
        "workspace_form": workspace_form,
        "team_form": team_form,
        "can_manage": can_manage_organization(request.user, organization),
    }
    return render(request, "pilot/organization_detail.html", context)


@login_required
def switch_organization(request):
    if request.method == "POST":
        organization_id = parse_id(request.POST.get("organization_id"))
        organization = None
        if organization_id:
            organization = Organization.objects.filter(
                pk=organization_id, memberships__user=request.user, is_active=True
            ).first()
        if organization:
            request.session["active_organization_id"] = organization.id
            messages.success(request, f"Switched to {organization.name}.")
        else:
            messages.error(request, "Select a valid organization.")
    return redirect(safe_next_url(request, request.POST.get("next")))


@login_required
def project_list(request):
    projects = (
        request.organization.projects.select_related("manager", "workspace")
        .prefetch_related("tasks")
        .order_by("-created_at")
    )
    return render(request, "pilot/project_list.html", {"projects": projects})


@login_required
def project_create(request):
    if not can_manage_organization(request.user, request.organization):
        return forbidden(request)
    if request.method == "POST":
        form = ProjectForm(request.organization, request.POST)
        form._request_user = request.user
        form._request_organization = request.organization
        if form.is_valid():
            project = form.save()
            messages.success(request, f"Created {project.code}.")
            return redirect("project-detail", pk=project.pk)
    else:
        form = ProjectForm(request.organization)
    return render(request, "pilot/project_form.html", {"form": form, "mode": "Create"})


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk, organization=request.organization)
    if not can_view_project(request.user, project):
        return forbidden(request)
    context = {
        "project": project,
        "metrics": overview(request.organization, project),
        "tasks": project.tasks.select_related("assignee", "milestone").prefetch_related("comments", "time_entries"),
        "milestones": project.milestones.all(),
        "members": project.project_members.select_related("user"),
        "reports": project.reports.all()[:6],
        "activities": project.activities.select_related("actor")[:10],
        "can_manage": can_manage_project(request.user, project),
    }
    return render(request, "pilot/project_detail.html", context)


@login_required
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk, organization=request.organization)
    if not can_manage_project(request.user, project):
        return forbidden(request)
    if request.method == "POST":
        form = ProjectForm(request.organization, request.POST, instance=project)
        form._request_user = request.user
        form._request_organization = request.organization
        if form.is_valid():
            form.save()
            messages.success(request, "Project updated.")
            return redirect("project-detail", pk=project.pk)
    else:
        form = ProjectForm(request.organization, instance=project)
    return render(request, "pilot/project_form.html", {"form": form, "mode": "Edit", "project": project})


@login_required
def board(request, pk):
    project = get_object_or_404(Project, pk=pk, organization=request.organization)
    if not can_view_project(request.user, project):
        return forbidden(request)
    columns = [
        {
            "key": key,
            "label": label,
            "tasks": [
                {
                    "id": task.id,
                    "title": task.title,
                    "description": task.description[:150],
                    "priority": task.priority,
                    "assignee": task.assignee.get_full_name() if task.assignee else "Unassigned",
                    "due": task.due_date.isoformat() if task.due_date else None,
                    "overdue": task.is_overdue,
                    "comments": task.comments.count(),
                    "hours": str(task.actual_hours),
                    "position": task.position,
                }
                for task in project.tasks.filter(status=key)
                .select_related("assignee")
                .prefetch_related("comments", "time_entries")
            ],
        }
        for key, label in Task.STATUSES
    ]
    return render(
        request,
        "pilot/board.html",
        {
            "project": project,
            "columns": columns,
            "board_data": serialize_board(project),
            "websocket_group": board_group(project.id),
            "can_edit": can_manage_project(request.user, project) or bool(project_role(request.user, project)),
        },
    )


@login_required
def task_create(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk, organization=request.organization)
    if (
        not can_manage_project(request.user, project)
        and not ProjectMember.objects.filter(project=project, user=request.user).exists()
    ):
        return forbidden(request)
    initial = {"project": project.id}
    if request.method == "POST":
        form = TaskForm(request.organization, request.POST, initial=initial)
        if form.is_valid():
            task = form.save(commit=False)
            task.organization = project.organization
            task.reporter = request.user
            task.save()
            messages.success(request, "Task created.")
            return redirect("task-detail", pk=task.pk)
    else:
        form = TaskForm(request.organization, initial=initial)
    return render(request, "pilot/task_form.html", {"form": form, "project": project, "mode": "Create"})


@login_required
def task_detail(request, pk):
    task = get_object_or_404(Task, pk=pk, organization=request.organization)
    if not can_view_project(request.user, task.project):
        return forbidden(request)
    comment_form = CommentForm(request.POST or None)
    attachment_form = AttachmentForm(request.POST or None, request.FILES or None)
    time_form = TimeEntryForm(request.POST or None)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "comment" and comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.task = task
            comment.author = request.user
            comment.save()
            messages.success(request, "Comment added.")
            return redirect("task-detail", pk=task.pk)
        if action == "attachment" and attachment_form.is_valid():
            try:
                create_attachment(task, request.user, attachment_form.cleaned_data["file"])
                messages.success(request, "Attachment uploaded.")
            except ValueError as exc:
                messages.error(request, str(exc))
            return redirect("task-detail", pk=task.pk)
        if action == "timer-start" and can_edit_task(request.user, task):
            try:
                start_timer(task, request.user, request.POST.get("description", ""))
                messages.success(request, "Timer started.")
            except ValueError as exc:
                messages.error(request, str(exc))
            return redirect("task-detail", pk=task.pk)
        if action == "timer-stop":
            entry = stop_timer(request.user)
            if entry:
                messages.success(request, f"Recorded {entry.duration}.")
            else:
                messages.info(request, "No running timer found.")
            return redirect("task-detail", pk=task.pk)
        if action == "manual-time" and can_edit_task(request.user, task) and time_form.is_valid():
            entry = time_form.save(commit=False)
            entry.task = task
            entry.user = request.user
            if entry.started_at and entry.ended_at:
                entry.duration_seconds = max(0, int((entry.ended_at - entry.started_at).total_seconds()))
            entry.save()
            messages.success(request, "Time entry recorded.")
            return redirect("task-detail", pk=task.pk)
        if action == "status" and can_edit_task(request.user, task):
            status_value = request.POST.get("status")
            if status_value in dict(Task.STATUSES):
                move_task(task, status_value, task.position, request.user)
                messages.success(request, "Task status updated.")
            return redirect("task-detail", pk=task.pk)
        messages.error(request, "Unable to complete that action.")
    context = {
        "task": task,
        "comments": task.comments.select_related("author"),
        "attachments": task.attachments.select_related("uploader"),
        "time_entries": task.time_entries.select_related("user"),
        "activities": task.activities.select_related("actor")[:12],
        "comment_form": comment_form,
        "attachment_form": attachment_form,
        "time_form": time_form,
        "running_timer": TimeEntry.objects.filter(user=request.user, is_running=True).first(),
        "can_edit": can_edit_task(request.user, task),
    }
    return render(request, "pilot/task_detail.html", context)


@login_required
def task_edit(request, pk):
    task = get_object_or_404(Task, pk=pk, organization=request.organization)
    if not can_edit_task(request.user, task):
        return forbidden(request)
    if request.method == "POST":
        form = TaskForm(request.organization, request.POST, instance=task)
        if form.is_valid():
            form.save()
            messages.success(request, "Task updated.")
            return redirect("task-detail", pk=task.pk)
    else:
        form = TaskForm(request.organization, instance=task)
    return render(
        request, "pilot/task_form.html", {"form": form, "project": task.project, "mode": "Edit", "task": task}
    )


@login_required
def milestone_create(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk, organization=request.organization)
    if not can_manage_project(request.user, project):
        return forbidden(request)
    if request.method == "POST":
        form = MilestoneForm(request.POST)
        if form.is_valid():
            milestone = form.save(commit=False)
            milestone.project = project
            milestone.save()
            log_activity(
                request.organization,
                request.user,
                "created milestone",
                f"Added milestone {milestone.title}",
                project=project,
            )
            messages.success(request, "Milestone added.")
            return redirect("project-detail", pk=project.pk)
    else:
        form = MilestoneForm()
    return render(request, "pilot/milestone_form.html", {"form": form, "project": project})


@login_required
def collaboration(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk, organization=request.organization)
    if not can_view_project(request.user, project):
        return forbidden(request)
    comment_form = CommentForm(request.POST or None)
    if request.method == "POST" and comment_form.is_valid():
        task_id = parse_id(request.POST.get("task_id"))
        task = project.tasks.filter(id=task_id).first() if task_id else None
        if task:
            comment = comment_form.save(commit=False)
            comment.task = task
            comment.author = request.user
            comment.save()
            messages.success(request, "Discussion message posted.")
            return redirect("collaboration", project_pk=project.pk)
        messages.error(request, "Select a valid task.")
    return render(
        request,
        "pilot/collaboration.html",
        {
            "project": project,
            "comments": TaskComment.objects.filter(task__project=project).select_related("author", "task")[:40],
            "activities": project.activities.select_related("actor", "task")[:40],
            "tasks": project.tasks.all(),
            "comment_form": comment_form,
        },
    )


@login_required
def time_tracking(request):
    organization = request.organization
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "timer-start":
            task_id = parse_id(request.POST.get("task_id"))
            task = Task.objects.filter(pk=task_id, organization=organization).first() if task_id else None
            if task:
                try:
                    start_timer(task, request.user, request.POST.get("description", ""))
                    messages.success(request, "Timer started.")
                except ValueError as exc:
                    messages.error(request, str(exc))
        elif action == "timer-stop":
            entry = stop_timer(request.user)
            if entry:
                messages.success(request, f"Recorded {entry.duration}.")
        return redirect("time-tracking")
    running = TimeEntry.objects.filter(user=request.user, is_running=True).select_related("task").first()
    entries = TimeEntry.objects.filter(task__organization=organization).select_related("task", "user")
    if not can_manage_organization(request.user, organization):
        entries = entries.filter(user=request.user)
    end = timezone.localdate()
    start = end - timedelta(days=6)
    filtered = entries.filter(started_at__date__range=[start, end])
    by_user = []
    for membership in organization.memberships.select_related("user"):
        user_entries = entries.filter(user=membership.user, ended_at__isnull=False)
        seconds = user_entries.aggregate(total=Sum("duration_seconds"))["total"] or 0
        if seconds:
            by_user.append({"user": membership.user.get_full_name(), "seconds": seconds})
    by_user = [row for row in by_user if row["seconds"]]
    context = {
        "running": running,
        "entries": filtered[:50],
        "by_user": sorted(by_user, key=lambda row: row["seconds"], reverse=True),
        "total_seconds": sum(row["seconds"] for row in by_user),
        "total_hours": round(sum(row["seconds"] for row in by_user) / 3600, 2),
        "period_start": start,
        "period_end": end,
        "tasks": Task.objects.filter(
            organization=organization, status__in=[Task.STATUS_TODO, Task.STATUS_IN_PROGRESS, Task.STATUS_REVIEW]
        ),
    }
    return render(request, "pilot/time_tracking.html", context)


@login_required
def assistant(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk, organization=request.organization)
    if not can_view_project(request.user, project):
        return forbidden(request)
    return render(request, "pilot/assistant.html", {"project": project, "insights": assistant_insights(project)})


@login_required
def analytics(request):
    project = None
    project_id = parse_id(request.GET.get("project"))
    if project_id:
        project = Project.objects.filter(pk=project_id, organization=request.organization).first()
    return render(
        request,
        "pilot/analytics.html",
        {
            "metrics": overview(request.organization, project),
            "projects": request.organization.projects.all(),
            "selected_project": project,
        },
    )


@login_required
def notifications(request):
    items = request.user.notifications.filter(organization=request.organization)
    if request.method == "POST" and request.POST.get("action") == "read-all":
        items.filter(read_at__isnull=True).update(read_at=timezone.now(), updated_at=timezone.now())
        messages.success(request, "All notifications marked as read.")
        return redirect("notifications")
    notification_id = parse_id(request.POST.get("notification_id"))
    if request.method == "POST" and notification_id:
        item = items.filter(pk=notification_id).first()
        if item:
            item.read_at = timezone.now()
            item.save(update_fields=["read_at", "updated_at"])
    return render(request, "pilot/notifications.html", {"notifications": items[:100]})


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(TaskAttachment, pk=pk, task__organization=request.organization)
    if not can_view_project(request.user, attachment.task.project):
        return forbidden(request)
    return FileResponse(
        attachment.file.open("rb"),
        content_type=attachment.content_type or "application/octet-stream",
        as_attachment=True,
        filename=attachment.original_name,
    )


@login_required
def activity_feed(request):
    return render(
        request,
        "pilot/activity.html",
        {"activities": request.organization.activities.select_related("actor", "project", "task")[:100]},
    )


@login_required
def reports(request):
    return render(
        request,
        "pilot/reports.html",
        {
            "reports": ProjectReport.objects.filter(project__organization=request.organization).select_related(
                "project"
            )[:50]
        },
    )
