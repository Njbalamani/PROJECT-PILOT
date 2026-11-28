"""REST API views: organization-scoped CRUD plus analytics and actions."""

from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Sum
from django.utils import timezone
from django.utils.functional import cached_property
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers as drf_serializers
from rest_framework import status as http_status
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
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
    Team,
    TimeEntry,
    Workspace,
)
from .permissions import (
    IsOrganizationMember,
    MilestonePermission,
    OrganizationPermission,
    ProjectPermission,
    TaskPermission,
    can_manage_organization,
    can_view_project,
    is_organization_admin,
)
from .serializers import (
    AuditLogSerializer,
    MilestoneSerializer,
    NotificationSerializer,
    OrganizationMemberSerializer,
    OrganizationSerializer,
    ProjectMemberSerializer,
    ProjectReportSerializer,
    ProjectSerializer,
    TaskActivitySerializer,
    TaskAttachmentSerializer,
    TaskCommentSerializer,
    TaskSerializer,
    TeamSerializer,
    TimeEntrySerializer,
    WorkspaceSerializer,
)
from .services import (
    assistant_insights,
    board_group,
    move_task,
    overview,
    serialize_board,
    start_timer,
    stop_timer,
)
from .utils import parse_id


class OrganizationScopedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsOrganizationMember]

    @cached_property
    def organization(self) -> Organization | None:
        request = self.request
        requested = parse_id(request.query_params.get("organization"))
        if requested and getattr(request, "organization", None) and request.organization.id != requested:
            membership = (
                OrganizationMember.objects.filter(
                    user=request.user, organization_id=requested, organization__is_active=True
                )
                .select_related("organization")
                .first()
            )
            if not membership:
                raise PermissionDenied("You do not belong to that organization.")
            return membership.organization
        return getattr(request, "organization", None)


class OrganizationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.all()

    @cached_property
    def organization(self):
        return getattr(self.request, "organization", None)

    def get_queryset(self):
        return Organization.objects.filter(memberships__user=self.request.user).distinct()

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated()]
        return [OrganizationPermission()]


class OrganizationMemberViewSet(OrganizationScopedViewSet):
    serializer_class = OrganizationMemberSerializer

    def get_queryset(self):
        return OrganizationMember.objects.filter(organization=self.organization).select_related("user", "organization")

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.required_roles = {OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN}
        else:
            self.required_roles = OrganizationMember.ROLE_VALUES
        return super().get_permissions()

    def perform_destroy(self, instance):
        if instance.role == OrganizationMember.ROLE_OWNER:
            raise PermissionDenied("The organization owner cannot be removed.")
        instance.delete()


class WorkspaceViewSet(OrganizationScopedViewSet):
    serializer_class = WorkspaceSerializer
    permission_classes = [IsOrganizationMember]

    def get_queryset(self):
        return Workspace.objects.filter(organization=self.organization).select_related("organization")

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.required_roles = OrganizationMember.PRIVILEGED_ROLES
        return super().get_permissions()


class TeamViewSet(OrganizationScopedViewSet):
    serializer_class = TeamSerializer
    permission_classes = [IsOrganizationMember]

    def get_queryset(self):
        return (
            Team.objects.filter(workspace__organization=self.organization)
            .select_related("workspace", "lead")
            .prefetch_related("members")
        )

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.required_roles = OrganizationMember.PRIVILEGED_ROLES
        return super().get_permissions()


class ProjectViewSet(OrganizationScopedViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [ProjectPermission]

    def get_queryset(self):
        return (
            Project.objects.filter(organization=self.organization)
            .select_related("organization", "workspace", "manager", "created_by")
            .prefetch_related("project_members__user")
        )

    @action(detail=True, methods=["get"], url_path="board")
    def board(self, request, pk=None):
        project = self.get_object()
        return Response({"project_id": project.id, "group": board_group(project.id), "board": serialize_board(project)})


class ProjectMemberViewSet(OrganizationScopedViewSet):
    serializer_class = ProjectMemberSerializer

    @cached_property
    def project(self):
        project = Project.objects.filter(id=self.kwargs.get("project_pk"), organization=self.organization).first()
        if not project:
            raise PermissionDenied("Project not found in the active organization.")
        return project

    def get_queryset(self):
        return ProjectMember.objects.filter(project=self.project).select_related("user")

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.required_roles = OrganizationMember.PRIVILEGED_ROLES
        return super().get_permissions()


class MilestoneViewSet(OrganizationScopedViewSet):
    serializer_class = MilestoneSerializer
    permission_classes = [MilestonePermission]

    def get_queryset(self):
        return Milestone.objects.filter(project__organization=self.organization).select_related("project")


class TaskViewSet(OrganizationScopedViewSet):
    serializer_class = TaskSerializer
    permission_classes = [TaskPermission]

    def get_queryset(self):
        return (
            Task.objects.filter(organization=self.organization)
            .select_related("project", "assignee", "reporter", "milestone")
            .prefetch_related("comments", "attachments", "time_entries")
        )

    @action(detail=True, methods=["post"], url_path="move")
    def move(self, request, pk=None):
        task = self.get_object()
        status_value = request.data.get("status")
        if status_value not in dict(Task.STATUSES):
            raise ValidationError({"status": "Invalid status."})
        try:
            position = int(request.data.get("position", task.position))
        except (TypeError, ValueError):
            raise ValidationError({"position": "Position must be an integer."})
        moved = move_task(task, status_value, position, request.user)
        return Response(self.get_serializer(moved).data)

    @action(detail=True, methods=["post"], url_path="timer/start")
    def timer_start(self, request, pk=None):
        task = self.get_object()
        try:
            entry = start_timer(task, request.user, request.data.get("description", ""))
        except ValueError as exc:
            raise ValidationError(str(exc))
        return Response(
            TimeEntrySerializer(entry, context=self.get_serializer_context()).data, http_status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"], url_path="timer/stop")
    def timer_stop(self, request, pk=None):
        task = self.get_object()
        entry = stop_timer(request.user)
        if not entry or entry.task_id != task.id:
            raise ValidationError("No active timer exists for this task.")
        return Response(TimeEntrySerializer(entry, context=self.get_serializer_context()).data)


class TaskCommentViewSet(OrganizationScopedViewSet):
    serializer_class = TaskCommentSerializer

    @cached_property
    def task(self):
        task = Task.objects.filter(id=self.kwargs.get("task_pk"), organization=self.organization).first()
        if not task:
            raise PermissionDenied("Task not found in the active organization.")
        return task

    def get_queryset(self):
        queryset = TaskComment.objects.filter(task__organization=self.organization).select_related("author", "task")
        if self.kwargs.get("task_pk"):
            queryset = queryset.filter(task_id=self.kwargs["task_pk"])
        return queryset

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            self.required_roles = OrganizationMember.PRIVILEGED_ROLES
        return super().get_permissions()

    def perform_destroy(self, instance):
        if instance.author_id != self.request.user.id and not can_manage_organization(
            self.request.user, instance.task.organization
        ):
            raise PermissionDenied("You can only delete your own comments.")
        super().perform_destroy(instance)


class TaskAttachmentViewSet(OrganizationScopedViewSet):
    serializer_class = TaskAttachmentSerializer

    @cached_property
    def task(self):
        task = Task.objects.filter(id=self.kwargs.get("task_pk"), organization=self.organization).first()
        if not task:
            raise PermissionDenied("Task not found in the active organization.")
        return task

    def get_queryset(self):
        queryset = TaskAttachment.objects.filter(task__organization=self.organization).select_related(
            "uploader", "task"
        )
        if self.kwargs.get("task_pk"):
            queryset = queryset.filter(task_id=self.kwargs["task_pk"])
        return queryset

    def perform_destroy(self, instance):
        if instance.uploader_id != self.request.user.id and not can_manage_organization(
            self.request.user, instance.task.organization
        ):
            raise PermissionDenied("You can only delete your own attachments.")
        super().perform_destroy(instance)


class TimeEntryViewSet(OrganizationScopedViewSet):
    serializer_class = TimeEntrySerializer
    queryset = TimeEntry.objects.all()

    def get_queryset(self):
        queryset = TimeEntry.objects.filter(task__organization=self.organization).select_related("task", "user")
        if not can_manage_organization(self.request.user, self.organization):
            queryset = queryset.filter(user=self.request.user)
        return queryset

    def perform_destroy(self, instance):
        if instance.user_id != self.request.user.id and not can_manage_organization(
            self.request.user, self.organization
        ):
            raise PermissionDenied("You can only delete your own time entries.")
        super().perform_destroy(instance)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    queryset = Notification.objects.all()

    def get_queryset(self):
        return Notification.objects.filter(
            recipient=self.request.user, organization=getattr(self.request, "organization", None)
        ).select_related("actor", "organization")

    @action(detail=True, methods=["post"], url_path="read")
    def read(self, request, pk=None):
        notification = self.get_object()
        if not notification.read_at:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at", "updated_at"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        count = (
            self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now(), updated_at=timezone.now())
        )
        return Response({"updated": count})


class TaskActivityViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TaskActivitySerializer

    def get_queryset(self):
        return TaskActivity.objects.filter(organization=getattr(self.request, "organization", None)).select_related(
            "actor", "project", "task"
        )


class ProjectReportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProjectReportSerializer

    def get_queryset(self):
        return ProjectReport.objects.filter(
            project__organization=getattr(self.request, "organization", None)
        ).select_related("project", "generated_by")


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.all()

    def get_queryset(self):
        organization = getattr(self.request, "organization", None)
        if not is_organization_admin(self.request.user, organization):
            raise PermissionDenied("Audit logs require an administrator role.")
        return AuditLog.objects.filter(organization=organization).select_related("actor")


class SwitchOrganizationView(APIView):
    @extend_schema(
        request=inline_serializer(
            name="SwitchOrganizationRequest",
            fields={"organization_id": drf_serializers.IntegerField()},
        ),
        responses=inline_serializer(name="SwitchOrganizationResponse", fields={}),
    )
    def post(self, request):
        organization_id = parse_id(request.data.get("organization_id"))
        membership = (
            OrganizationMember.objects.filter(
                user=request.user, organization_id=organization_id, organization__is_active=True
            )
            .select_related("organization")
            .first()
        )
        if not membership:
            raise PermissionDenied("You do not belong to that organization.")
        request.session["active_organization_id"] = membership.organization_id
        return Response(
            {"organization": OrganizationSerializer(membership.organization, context={"request": request}).data}
        )


class AnalyticsOverviewView(APIView):
    @extend_schema(responses=inline_serializer(name="AnalyticsOverviewResponse", fields={}))
    def get(self, request):
        organization = getattr(request, "organization", None)
        project = None
        project_id = parse_id(request.query_params.get("project"))
        if project_id:
            project = Project.objects.filter(id=project_id, organization=organization).first()
            if not project or not can_view_project(request.user, project):
                raise PermissionDenied("Project not available.")
        return Response(overview(organization, project))


class AssistantInsightsView(APIView):
    @extend_schema(responses=inline_serializer(name="AssistantInsightsResponse", fields={}))
    def get(self, request, project_id):
        project = Project.objects.filter(id=project_id, organization=getattr(request, "organization", None)).first()
        if not project or not can_view_project(request.user, project):
            raise PermissionDenied("Project not available.")
        return Response(assistant_insights(project))


class BoardSnapshotView(APIView):
    @extend_schema(responses=inline_serializer(name="BoardSnapshotResponse", fields={}))
    def get(self, request, project_id):
        project = Project.objects.filter(id=project_id, organization=getattr(request, "organization", None)).first()
        if not project or not can_view_project(request.user, project):
            raise PermissionDenied("Project not available.")
        return Response({"project_id": project.id, "group": board_group(project.id), "board": serialize_board(project)})


class TimesheetView(APIView):
    @extend_schema(responses=inline_serializer(name="TimesheetResponse", fields={}))
    def get(self, request):
        organization = getattr(request, "organization", None)
        end_raw = request.query_params.get("to") or timezone.localdate().isoformat()
        try:
            end_date = date.fromisoformat(end_raw)
        except ValueError:
            raise ValidationError("Dates must use YYYY-MM-DD format.")
        start_raw = request.query_params.get("from") or (end_date - timedelta(days=7)).isoformat()
        try:
            start_date = date.fromisoformat(start_raw)
        except ValueError:
            raise ValidationError("Dates must use YYYY-MM-DD format.")
        if end_date < start_date:
            raise ValidationError("'to' must be on or after 'from'.")

        entries = TimeEntry.objects.filter(
            task__organization=organization,
            started_at__date__range=[start_date, end_date],
            ended_at__isnull=False,
        ).select_related("task", "user")
        user_id = parse_id(request.query_params.get("user"))
        if can_manage_organization(request.user, organization):
            if user_id:
                entries = entries.filter(user_id=user_id)
        else:
            entries = entries.filter(user=request.user)

        rows = [
            {
                "id": entry.id,
                "date": timezone.localdate(entry.started_at).isoformat(),
                "user": entry.user.get_full_name(),
                "task": entry.task.title,
                "task_id": entry.task_id,
                "project": entry.task.project.name,
                "description": entry.description,
                "duration": entry.duration,
                "seconds": entry.duration_seconds,
                "billable": entry.billable,
            }
            for entry in entries
        ]
        totals = entries.aggregate(seconds=Sum("duration_seconds"))["seconds"] or 0
        return Response(
            {
                "from": start_date.isoformat(),
                "to": end_date.isoformat(),
                "rows": rows,
                "total_seconds": totals,
                "total_hours": round(totals / 3600, 2),
            }
        )
