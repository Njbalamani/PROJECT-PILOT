"""Regression tests for server-rendered create, edit, and action flows."""

from django.test import TestCase
from django.urls import reverse

from pilot.models import Milestone, Notification, Organization, TaskComment, Team, TimeEntry, Workspace
from pilot.tests.factories import create_organization, create_project, create_task, create_user, create_workspace


class WebFlowTests(TestCase):
    def setUp(self):
        self.user = create_user("flowowner", first_name="Flow")
        self.organization = create_organization("Flow Org", self.user)
        self.workspace = create_workspace(self.organization, self.user)
        self.project = create_project(self.organization, self.workspace, self.user)
        self.task = create_task(self.project, title="Flow task")
        self.client.force_login(self.user)

    def test_organization_detail_creates_workspace_and_team(self):
        url = reverse("organization-detail", args=[self.organization.pk])
        response = self.client.post(
            url, {"action": "workspace", "name": "Operations", "description": "Delivery operations"}
        )
        self.assertRedirects(response, url, fetch_redirect_response=False)
        workspace = Workspace.objects.get(organization=self.organization, name="Operations")

        response = self.client.post(
            url,
            {
                "action": "team",
                "workspace": workspace.pk,
                "name": "Platform Team",
                "lead": self.user.pk,
                "members": [self.user.pk],
            },
        )
        self.assertRedirects(response, url, fetch_redirect_response=False)
        self.assertTrue(Team.objects.filter(workspace=workspace, name="Platform Team").exists())

    def test_project_create_edit_and_invalid_date_range(self):
        response = self.client.post(
            reverse("project-create"),
            {
                "workspace": self.workspace.pk,
                "name": "Apollo",
                "code": "APO-1",
                "description": "New initiative",
                "status": "active",
                "priority": "medium",
                "manager": self.user.pk,
                "color": "#4f46e5",
                "start_date": "2026-01-01",
                "end_date": "2026-12-01",
            },
        )
        self.assertEqual(response.status_code, 302)
        project = self.organization.projects.get(code="APO-1")

        response = self.client.post(
            reverse("project-edit", args=[project.pk]),
            {
                "workspace": self.workspace.pk,
                "name": "Apollo Rebrand",
                "code": "APO-1",
                "status": "active",
                "priority": "medium",
                "manager": self.user.pk,
                "color": "#4f46e5",
                "start_date": "2026-01-01",
                "end_date": "2026-12-01",
            },
        )
        self.assertEqual(response.status_code, 302)
        project.refresh_from_db()
        self.assertEqual(project.name, "Apollo Rebrand")

        response = self.client.post(
            reverse("project-edit", args=[project.pk]),
            {
                "workspace": self.workspace.pk,
                "name": "Apollo Rebrand",
                "code": "APO-1",
                "status": "active",
                "priority": "medium",
                "manager": self.user.pk,
                "color": "#4f46e5",
                "start_date": "2026-02-01",
                "end_date": "2026-01-01",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "End date must be on or after the start date.")

    def test_task_create_edit_comment_and_status(self):
        response = self.client.post(
            reverse("task-create", args=[self.project.pk]),
            {
                "project": self.project.pk,
                "title": "Web task",
                "status": "todo",
                "priority": "medium",
                "estimate_hours": "0.00",
                "labels": "ui, frontend",
            },
        )
        self.assertEqual(response.status_code, 302)
        task = self.project.tasks.get(title="Web task")
        self.assertEqual(task.labels, ["ui", "frontend"])

        response = self.client.post(
            reverse("task-edit", args=[task.pk]),
            {
                "project": self.project.pk,
                "title": "Web task updated",
                "status": "todo",
                "priority": "medium",
                "estimate_hours": "0.00",
            },
        )
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.title, "Web task updated")

        response = self.client.post(
            reverse("task-detail", args=[task.pk]), {"action": "comment", "body": "Ready for review"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TaskComment.objects.filter(task=task, body="Ready for review").exists())

        response = self.client.post(reverse("task-detail", args=[task.pk]), {"action": "status", "status": "completed"})
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, "completed")

    def test_milestone_and_collaboration_creation(self):
        response = self.client.post(
            reverse("milestone-create", args=[self.project.pk]),
            {"title": "Launch", "due_date": "2026-12-01", "status": "pending"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Milestone.objects.filter(project=self.project, title="Launch").exists())

        response = self.client.post(
            reverse("collaboration", args=[self.project.pk]),
            {"body": "Daily sync notes", "task_id": self.task.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TaskComment.objects.filter(task=self.task, body="Daily sync notes").exists())

    def test_task_timer_and_manual_time_actions(self):
        url = reverse("task-detail", args=[self.task.pk])
        response = self.client.post(url, {"action": "timer-start", "description": "Coding"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TimeEntry.objects.filter(task=self.task, user=self.user, is_running=True).exists())

        response = self.client.post(url, {"action": "timer-stop"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(TimeEntry.objects.filter(user=self.user, is_running=True).exists())

        response = self.client.post(
            url,
            {
                "action": "manual-time",
                "description": "Review",
                "started_at": "2026-11-20T09:00",
                "ended_at": "2026-11-20T10:30",
            },
        )
        self.assertEqual(response.status_code, 302)
        entry = TimeEntry.objects.get(task=self.task, user=self.user, description="Review")
        self.assertEqual(entry.duration_seconds, 5400)

    def test_time_tracking_start_and_stop(self):
        response = self.client.post(
            reverse("time-tracking"),
            {"action": "timer-start", "task_id": self.task.pk, "description": "Board work"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(TimeEntry.objects.filter(task=self.task, user=self.user, is_running=True).exists())

        response = self.client.post(reverse("time-tracking"), {"action": "timer-stop"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(TimeEntry.objects.filter(user=self.user, is_running=True).exists())

    def test_notification_single_and_bulk_read(self):
        first = Notification.objects.create(
            recipient=self.user, organization=self.organization, kind=Notification.KIND_SYSTEM, title="First"
        )
        second = Notification.objects.create(
            recipient=self.user, organization=self.organization, kind=Notification.KIND_SYSTEM, title="Second"
        )
        url = reverse("notifications")

        response = self.client.post(url, {"notification_id": first.pk})
        self.assertEqual(response.status_code, 200)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNotNone(first.read_at)
        self.assertIsNone(second.read_at)

        response = self.client.post(url, {"action": "read-all"})
        self.assertEqual(response.status_code, 302)
        second.refresh_from_db()
        self.assertIsNotNone(second.read_at)

    def test_organization_create_switch_and_logout(self):
        response = self.client.post(
            reverse("organization-create"), {"name": "Second Org", "description": "Additional workspace"}
        )
        self.assertEqual(response.status_code, 302)
        organization = Organization.objects.get(name="Second Org")
        self.assertEqual(self.client.session["active_organization_id"], organization.pk)

        response = self.client.post(
            reverse("organization-switch"),
            {"organization_id": self.organization.pk, "next": reverse("project-list")},
        )
        self.assertRedirects(response, reverse("project-list"), fetch_redirect_response=False)
        self.assertEqual(self.client.session["active_organization_id"], self.organization.pk)

        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
