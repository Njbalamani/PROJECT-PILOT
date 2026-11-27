"""REST API URL configuration."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .api_views import (
    AnalyticsOverviewView,
    AssistantInsightsView,
    AuditLogViewSet,
    BoardSnapshotView,
    MilestoneViewSet,
    NotificationViewSet,
    OrganizationMemberViewSet,
    OrganizationViewSet,
    ProjectMemberViewSet,
    ProjectReportViewSet,
    ProjectViewSet,
    SwitchOrganizationView,
    TaskActivityViewSet,
    TaskAttachmentViewSet,
    TaskCommentViewSet,
    TaskViewSet,
    TeamViewSet,
    TimeEntryViewSet,
    TimesheetView,
    WorkspaceViewSet,
)

app_name = "api"

router = DefaultRouter()
router.register("organizations", OrganizationViewSet, basename="organization")
router.register("organization-members", OrganizationMemberViewSet, basename="organizationmember")
router.register("workspaces", WorkspaceViewSet, basename="workspace")
router.register("teams", TeamViewSet, basename="team")
router.register("projects", ProjectViewSet, basename="project")
router.register("milestones", MilestoneViewSet, basename="milestone")
router.register("tasks", TaskViewSet, basename="task")
router.register("comments", TaskCommentViewSet, basename="comment")
router.register("attachments", TaskAttachmentViewSet, basename="attachment")
router.register("time-entries", TimeEntryViewSet, basename="timeentry")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("activities", TaskActivityViewSet, basename="activity")
router.register("reports", ProjectReportViewSet, basename="report")
router.register("audit-logs", AuditLogViewSet, basename="auditlog")

urlpatterns = [
    path("switch-organization/", SwitchOrganizationView.as_view(), name="switch-organization"),
    path("analytics/overview/", AnalyticsOverviewView.as_view(), name="analytics-overview"),
    path("assistant/projects/<int:project_id>/insights/", AssistantInsightsView.as_view(), name="assistant-insights"),
    path("board/projects/<int:project_id>/", BoardSnapshotView.as_view(), name="board-snapshot"),
    path("timesheet/", TimesheetView.as_view(), name="timesheet"),
    path(
        "projects/<int:project_pk>/members/",
        ProjectMemberViewSet.as_view({"get": "list", "post": "create"}),
        name="project-members-nested",
    ),
    path(
        "tasks/<int:task_pk>/comments/",
        TaskCommentViewSet.as_view({"get": "list", "post": "create"}),
        name="task-comments-nested",
    ),
    path(
        "tasks/<int:task_pk>/attachments/",
        TaskAttachmentViewSet.as_view({"get": "list", "post": "create"}),
        name="task-attachments-nested",
    ),
    path("", include(router.urls)),
]
