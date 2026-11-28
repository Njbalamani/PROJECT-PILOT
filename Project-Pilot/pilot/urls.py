"""Web URL configuration for ProjectPilot."""

from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("login/", views.signin, name="login"),
    path("logout/", views.signout, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("organizations/", views.organization_list, name="organization-list"),
    path("organizations/new/", views.organization_create, name="organization-create"),
    path("organizations/<int:pk>/", views.organization_detail, name="organization-detail"),
    path("organizations/switch/", views.switch_organization, name="organization-switch"),
    path("projects/", views.project_list, name="project-list"),
    path("projects/new/", views.project_create, name="project-create"),
    path("projects/<int:pk>/", views.project_detail, name="project-detail"),
    path("projects/<int:pk>/edit/", views.project_edit, name="project-edit"),
    path("projects/<int:pk>/board/", views.board, name="board"),
    path("projects/<int:project_pk>/tasks/new/", views.task_create, name="task-create"),
    path("projects/<int:project_pk>/milestones/new/", views.milestone_create, name="milestone-create"),
    path("projects/<int:project_pk>/collaboration/", views.collaboration, name="collaboration"),
    path("projects/<int:project_pk>/assistant/", views.assistant, name="assistant"),
    path("tasks/<int:pk>/", views.task_detail, name="task-detail"),
    path("tasks/<int:pk>/edit/", views.task_edit, name="task-edit"),
    path("attachments/<int:pk>/download/", views.attachment_download, name="attachment-download"),
    path("time/", views.time_tracking, name="time-tracking"),
    path("analytics/", views.analytics, name="analytics"),
    path("notifications/", views.notifications, name="notifications"),
    path("activity/", views.activity_feed, name="activity"),
    path("reports/", views.reports, name="reports"),
]
