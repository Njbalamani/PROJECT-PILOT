"""Tests for project and task lifecycle APIs."""

from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from pilot.models import (
    AuditLog,
    Milestone,
    Notification,
    OrganizationMember,
    Project,
    ProjectMember,
    Task,
    TaskActivity,
    TaskAttachment,
    TaskComment,
    TimeEntry,
)
from pilot.tests.factories import (
    add_member,
    create_organization,
    create_project,
    create_task,
    create_user,
    create_workspace,
)


class ProjectTaskTests(TestCase):
    def setUp(self):
        self.owner = create_user("owner", first_name="Olivia")
        self.member = create_user("member", first_name="Maya")
        self.outsider = create_user("outsider")
        self.organization = create_organization("Northstar", self.owner)
        add_member(self.organization, self.member)
        self.workspace = create_workspace(self.organization, self.owner)
        self.client = APIClient()
        self.client.force_login(self.owner)

    def test_project_creation_assigns_manager_membership(self):
        response = self.client.post(
            reverse("api:project-list"),
            {
                "workspace": self.workspace.id,
                "name": "Orion",
                "code": "ORI-1",
                "description": "Platform launch",
                "objectives": "Ship the release",
                "status": Project.STATUS_ACTIVE,
                "manager": self.owner.id,
                "member_ids": [self.member.id],
                "start_date": date.today().isoformat(),
                "end_date": (date.today() + timedelta(days=30)).isoformat(),
                "color": "#d4af37",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        project = Project.objects.get(code="ORI-1")
        self.assertTrue(
            ProjectMember.objects.filter(project=project, user=self.owner, role=ProjectMember.ROLE_MANAGER).exists()
        )
        self.assertTrue(ProjectMember.objects.filter(project=project, user=self.member).exists())
        self.assertTrue(TaskActivity.objects.filter(project=project, verb="created project").exists())

    def test_task_assignment_creates_notification_and_activity(self):
        project = create_project(self.organization, self.workspace, self.owner)
        response = self.client.post(
            reverse("api:task-list"),
            {
                "project": project.id,
                "title": "Design schema",
                "description": "Model the domain",
                "priority": "high",
                "assignee": self.member.id,
                "due_date": (date.today() + timedelta(days=3)).isoformat(),
                "estimate_hours": "8.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        task = Task.objects.get(title="Design schema")
        self.assertEqual(task.assignee, self.member)
        self.assertTrue(Notification.objects.filter(recipient=self.member, payload__task_id=task.id).exists())
        self.assertTrue(TaskActivity.objects.filter(task=task, verb="created task").exists())

    def test_kanban_move_updates_status_and_logs_activity(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project, title="Move me")
        response = self.client.post(
            reverse("api:task-move", args=[task.id]),
            {"status": Task.STATUS_IN_PROGRESS, "position": 2},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_IN_PROGRESS)
        self.assertEqual(task.position, 2)
        self.assertTrue(TaskActivity.objects.filter(task=task, verb="moved task").exists())

    def test_comments_mentions_and_attachments(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project, title="Collaborate", assignee=self.owner)
        response = self.client.post(
            reverse("api:task-comments-nested", args=[task.id]),
            {"body": f"Please review @{self.member.username}"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(TaskComment.objects.filter(task=task).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.member, kind=Notification.KIND_MENTION).exists())

        upload = SimpleUploadedFile("notes.txt", b"Meeting notes", content_type="text/html")
        response = self.client.post(
            reverse("api:task-attachments-nested", args=[task.id]), {"file": upload}, format="multipart"
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(TaskAttachment.objects.filter(task=task).count(), 1)
        self.assertEqual(TaskAttachment.objects.get(task=task).content_type, "text/plain")

    def test_rejects_disallowed_attachment_type(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project)
        upload = SimpleUploadedFile("malware.exe", b"binary", content_type="application/octet-stream")
        response = self.client.post(
            reverse("api:task-attachments-nested", args=[task.id]), {"file": upload}, format="multipart"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(TaskAttachment.objects.count(), 0)

    def test_timer_start_stop_records_duration(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project)
        response = self.client.post(
            reverse("api:task-timer-start", args=[task.id]), {"description": "Coding"}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(TimeEntry.objects.filter(user=self.owner, is_running=True).exists())
        entry = TimeEntry.objects.get(user=self.owner, is_running=True)
        TimeEntry.objects.filter(pk=entry.pk).update(started_at=entry.started_at - timedelta(minutes=15))
        response = self.client.post(reverse("api:task-timer-stop", args=[task.id]), {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        entry.refresh_from_db()
        self.assertFalse(entry.is_running)
        self.assertGreaterEqual(entry.duration_seconds, 899)

    def test_only_one_timer_per_user(self):
        project = create_project(self.organization, self.workspace, self.owner)
        first = create_task(project, title="First")
        second = create_task(project, title="Second")
        self.client.post(reverse("api:task-timer-start", args=[first.id]), {}, format="json")
        response = self.client.post(reverse("api:task-timer-start", args=[second.id]), {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(TimeEntry.objects.filter(user=self.owner, is_running=True).count(), 1)

    def test_cross_organization_task_is_not_visible(self):
        foreign_owner = create_user("foreign")
        foreign_org = create_organization("Foreign", foreign_owner)
        foreign_ws = create_workspace(foreign_org, foreign_owner)
        foreign_project = create_project(foreign_org, foreign_ws, foreign_owner, code="FOR-1", name="Foreign")
        foreign_task = create_task(foreign_project, title="Secret")
        response = self.client.get(reverse("api:task-detail", args=[foreign_task.id]))
        self.assertEqual(response.status_code, 404)

    def test_member_cannot_create_project(self):
        client = APIClient()
        client.force_login(self.member)
        response = client.post(
            reverse("api:project-list"),
            {"workspace": self.workspace.id, "name": "Denied", "code": "DEN-1"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_analytics_uses_real_records(self):
        project = create_project(self.organization, self.workspace, self.owner)
        create_task(project, title="Done", status=Task.STATUS_COMPLETED)
        overdue = create_task(project, title="Late", due_date=date.today() - timedelta(days=2))
        response = self.client.get(reverse("api:analytics-overview"), {"project": project.id})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_tasks"], 2)
        self.assertEqual(data["completed_tasks"], 1)
        self.assertEqual(data["completion_rate"], 50.0)
        self.assertEqual(data["overdue_tasks"], 1)
        self.assertEqual(overdue.title, "Late")

    def test_project_analytics_counts_only_selected_project_milestones(self):
        project = create_project(self.organization, self.workspace, self.owner)
        other = create_project(self.organization, self.workspace, self.owner, code="PP-2", name="Other")
        Milestone.objects.create(project=project, title="Selected milestone", due_date=date.today())
        Milestone.objects.create(project=other, title="Other milestone", due_date=date.today())
        response = self.client.get(reverse("api:analytics-overview"), {"project": project.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_milestones"], 1)

    def test_invalid_identifiers_do_not_crash(self):
        response = self.client.post(reverse("api:switch-organization"), {"organization_id": "abc"}, format="json")
        self.assertEqual(response.status_code, 403)
        response = self.client.get(reverse("api:analytics-overview"), {"project": "abc"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["project_id"])
        response = self.client.get(reverse("api:timesheet"), {"to": "garbage"})
        self.assertEqual(response.status_code, 400)

    def test_failed_task_status_patch_does_not_log_activity(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project, title="Keep history clean")
        before = TaskActivity.objects.filter(task=task).count()
        response = self.client.patch(reverse("api:task-detail", args=[task.id]), {"status": "bogus"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(TaskActivity.objects.filter(task=task).count(), before)

    def test_owner_role_cannot_be_changed_by_admin(self):
        admin = create_user("adminuser")
        add_member(self.organization, admin, role=OrganizationMember.ROLE_ADMIN)
        owner_membership = OrganizationMember.objects.get(user=self.owner, organization=self.organization)
        client = APIClient()
        client.force_login(admin)
        response = client.patch(
            reverse("api:organizationmember-detail", args=[owner_membership.id]),
            {"role": OrganizationMember.ROLE_MEMBER},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        owner_membership.refresh_from_db()
        self.assertEqual(owner_membership.role, OrganizationMember.ROLE_OWNER)

    def test_time_entry_duration_is_derived_from_recorded_times(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project)
        response = self.client.post(
            reverse("api:timeentry-list"),
            {
                "task": task.id,
                "description": "Focused work",
                "started_at": "2026-01-01T09:00:00Z",
                "ended_at": "2026-01-01T10:00:00Z",
                "duration_seconds": 999999,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["duration_seconds"], 3600)

    def test_timesheet_does_not_expose_another_members_entries(self):
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project)
        now = timezone.now()
        TimeEntry.objects.create(
            task=task,
            user=self.owner,
            started_at=now - timedelta(hours=3),
            ended_at=now - timedelta(hours=2),
            duration_seconds=3600,
        )
        own_entry = TimeEntry.objects.create(
            task=task,
            user=self.member,
            started_at=now - timedelta(hours=1),
            ended_at=now,
            duration_seconds=3600,
        )
        client = APIClient()
        client.force_login(self.member)
        response = client.get(reverse("api:timesheet"), {"user": self.owner.id})
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.json()["rows"]]
        self.assertEqual(ids, [own_entry.id])

    def test_board_snapshot_returns_live_board_and_blocks_other_organizations(self):
        project = create_project(self.organization, self.workspace, self.owner)
        create_task(project, title="Board task", status=Task.STATUS_IN_PROGRESS)
        response = self.client.get(reverse("api:board-snapshot", args=[project.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["board"]["in_progress"][0]["title"], "Board task")

        foreign_owner = create_user("board-foreign")
        foreign_org = create_organization("Board Foreign", foreign_owner)
        foreign_ws = create_workspace(foreign_org, foreign_owner)
        foreign_project = create_project(foreign_org, foreign_ws, foreign_owner, code="BF-1", name="Foreign")
        response = self.client.get(reverse("api:board-snapshot", args=[foreign_project.id]))
        self.assertEqual(response.status_code, 403)

    def test_notification_read_action_only_touches_own_notification(self):
        notification = Notification.objects.create(
            recipient=self.owner,
            organization=self.organization,
            kind=Notification.KIND_SYSTEM,
            title="Ready",
            body="Deployment complete",
        )
        response = self.client.post(reverse("api:notification-read", args=[notification.id]), {}, format="json")
        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

        other = Notification.objects.create(
            recipient=self.member,
            organization=self.organization,
            kind=Notification.KIND_SYSTEM,
            title="Private",
            body="For another member",
        )
        response = self.client.post(reverse("api:notification-read", args=[other.id]), {}, format="json")
        self.assertEqual(response.status_code, 404)
        other.refresh_from_db()
        self.assertIsNone(other.read_at)

    def test_audit_logs_require_admin_role(self):
        AuditLog.objects.create(
            organization=self.organization,
            actor=self.owner,
            action="project.created",
            entity_type="Project",
        )
        manager = create_user("orgmanager")
        add_member(self.organization, manager, role=OrganizationMember.ROLE_MANAGER)
        client = APIClient()
        client.force_login(manager)
        self.assertEqual(client.get(reverse("api:auditlog-list")).status_code, 403)

        admin = create_user("admin-auditor")
        add_member(self.organization, admin, role=OrganizationMember.ROLE_ADMIN)
        client.force_login(admin)
        response = client.get(reverse("api:auditlog-list"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json())

    def test_milestone_writes_require_project_management_permission(self):
        project = create_project(self.organization, self.workspace, self.owner)
        viewer = create_user("vieweruser")
        add_member(self.organization, viewer, role=OrganizationMember.ROLE_VIEWER)
        client = APIClient()
        client.force_login(viewer)
        response = client.post(
            reverse("api:milestone-list"),
            {"project": project.id, "title": "Blocked", "due_date": date.today().isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        manager = create_user("project-manager")
        add_member(self.organization, manager, role=OrganizationMember.ROLE_MEMBER)
        ProjectMember.objects.create(project=project, user=manager, role=ProjectMember.ROLE_MANAGER)
        client.force_login(manager)
        response = client.post(
            reverse("api:milestone-list"),
            {"project": project.id, "title": "Allowed", "due_date": date.today().isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
