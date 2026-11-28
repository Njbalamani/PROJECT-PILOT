"""Authorization and serializer validation regression tests."""

from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from pilot.models import (
    AuditLog,
    Milestone,
    OrganizationMember,
    ProjectMember,
    TaskActivity,
    TimeEntry,
)
from pilot.permissions import (
    IsOrganizationMember,
    MilestonePermission,
    OrganizationPermission,
    ProjectPermission,
    TaskPermission,
    can_edit_task,
    can_manage_project,
    can_view_project,
    organization_role,
    project_role,
)

from .factories import add_member, create_organization, create_project, create_task, create_user, create_workspace


class PermissionHelperTests(TestCase):
    def test_role_helpers_reject_missing_context(self):
        owner = create_user("helper-owner")
        organization = create_organization("Helper Org", owner)
        project = create_project(organization, create_workspace(organization, owner), owner)
        anonymous = AnonymousUser()

        self.assertIsNone(organization_role(anonymous, organization))
        self.assertIsNone(organization_role(owner, None))
        self.assertIsNone(project_role(anonymous, project))
        self.assertIsNone(project_role(owner, None))
        self.assertFalse(can_manage_project(owner, None))
        self.assertFalse(can_edit_task(owner, None))
        self.assertFalse(can_view_project(anonymous, project))
        self.assertFalse(can_view_project(owner, None))

    def test_task_edit_permissions_follow_assignment_and_membership(self):
        owner = create_user("task-owner")
        organization = create_organization("Task Org", owner)
        workspace = create_workspace(organization, owner)
        project = create_project(organization, workspace, owner)
        assignee = create_user("task-assignee")
        contributor = create_user("task-contributor")
        outsider = create_user("task-outsider")
        for user in (assignee, contributor, outsider):
            add_member(organization, user)
        ProjectMember.objects.create(
            project=project,
            user=contributor,
            role=ProjectMember.ROLE_CONTRIBUTOR,
        )
        task = create_task(project, assignee=assignee)

        self.assertTrue(can_edit_task(owner, task))
        self.assertTrue(can_edit_task(assignee, task))
        self.assertTrue(can_edit_task(contributor, task))
        self.assertFalse(can_edit_task(outsider, task))

    def test_organization_permission_enforces_method_roles(self):
        owner = create_user("org-owner")
        organization = create_organization("Org Roles", owner)
        manager = add_member(organization, create_user("org-manager"), OrganizationMember.ROLE_MANAGER)
        admin = add_member(organization, create_user("org-admin"), OrganizationMember.ROLE_ADMIN)
        viewer = add_member(organization, create_user("org-viewer"), OrganizationMember.ROLE_VIEWER)
        outsider = create_user("org-outsider")
        permission = OrganizationPermission()
        view = SimpleNamespace(organization=organization)

        def request(user, method="GET"):
            return SimpleNamespace(user=user, method=method, data={}, organization=organization)

        self.assertFalse(IsOrganizationMember().has_permission(request(AnonymousUser()), view))
        self.assertFalse(IsOrganizationMember().has_permission(request(outsider), SimpleNamespace()))
        self.assertFalse(IsOrganizationMember().has_permission(request(outsider), view))
        self.assertTrue(IsOrganizationMember().has_permission(request(owner), view))
        self.assertFalse(permission.has_object_permission(request(outsider), view, organization))
        self.assertTrue(permission.has_object_permission(request(viewer.user), view, organization))
        self.assertFalse(permission.has_object_permission(request(manager.user, "DELETE"), view, organization))
        self.assertTrue(permission.has_object_permission(request(admin.user, "DELETE"), view, organization))
        self.assertFalse(permission.has_object_permission(request(viewer.user, "PATCH"), view, organization))
        self.assertTrue(permission.has_object_permission(request(manager.user, "PATCH"), view, organization))

    def test_project_and_milestone_permissions_enforce_object_roles(self):
        owner = create_user("project-owner")
        organization = create_organization("Project Roles", owner)
        workspace = create_workspace(organization, owner)
        project = create_project(organization, workspace, owner)
        viewer = create_user("project-viewer")
        manager = create_user("project-manager")
        add_member(organization, viewer, OrganizationMember.ROLE_VIEWER)
        add_member(organization, manager)
        ProjectMember.objects.create(project=project, user=manager, role=ProjectMember.ROLE_MANAGER)
        milestone = Milestone.objects.create(project=project, title="Discovery", status="open")

        def request(user, method="GET", data=None, action=None):
            return SimpleNamespace(
                user=user,
                method=method,
                data=data or {},
                organization=organization,
            ), SimpleNamespace(organization=organization, action=action)

        project_permission = ProjectPermission()
        viewer_request, view = request(viewer, "POST")
        self.assertTrue(project_permission.has_permission(*request(viewer)))
        self.assertFalse(project_permission.has_permission(viewer_request, view))
        self.assertTrue(project_permission.has_permission(*request(owner, "POST")))
        viewer_get, view = request(viewer)
        self.assertTrue(project_permission.has_object_permission(viewer_get, view, project))
        viewer_patch, view = request(viewer, "PATCH")
        self.assertFalse(project_permission.has_object_permission(viewer_patch, view, project))
        manager_patch, view = request(manager, "PATCH")
        self.assertTrue(project_permission.has_object_permission(manager_patch, view, project))
        manager_delete, view = request(manager, "DELETE")
        self.assertTrue(project_permission.has_object_permission(manager_delete, view, project))

        milestone_permission = MilestonePermission()
        viewer_create, view = request(viewer, "POST", {"project": project.id}, "create")
        self.assertFalse(milestone_permission.has_permission(viewer_create, view))
        manager_create, view = request(manager, "POST", {"project": project.id}, "create")
        self.assertTrue(milestone_permission.has_permission(manager_create, view))
        owner_create, view = request(owner, "POST", {"project": project.id}, "create")
        self.assertTrue(milestone_permission.has_permission(owner_create, view))
        viewer_get, view = request(viewer)
        self.assertTrue(milestone_permission.has_object_permission(viewer_get, view, milestone))
        viewer_patch, view = request(viewer, "PATCH")
        self.assertFalse(milestone_permission.has_object_permission(viewer_patch, view, milestone))
        manager_patch, view = request(manager, "PATCH")
        self.assertTrue(milestone_permission.has_object_permission(manager_patch, view, milestone))

    def test_task_permission_requires_project_membership_to_create(self):
        owner = create_user("task-perm-owner")
        organization = create_organization("Task Perms", owner)
        workspace = create_workspace(organization, owner)
        project = create_project(organization, workspace, owner)
        viewer = create_user("task-perm-viewer")
        add_member(organization, viewer, OrganizationMember.ROLE_VIEWER)

        def request(user, method="GET", data=None, action=None):
            return SimpleNamespace(
                user=user, method=method, data=data or {}, organization=organization
            ), SimpleNamespace(organization=organization, action=action)

        permission = TaskPermission()
        viewer_create, view = request(viewer, "POST", {"project": project.id}, "create")
        self.assertFalse(permission.has_permission(viewer_create, view))
        viewer_get, view = request(viewer)
        self.assertTrue(permission.has_permission(viewer_get, view))
        self.assertTrue(permission.has_object_permission(viewer_get, view, create_task(project)))
        viewer_patch, view = request(viewer, "PATCH")
        self.assertFalse(permission.has_object_permission(viewer_patch, view, create_task(project)))
        viewer_delete, view = request(viewer, "DELETE")
        self.assertFalse(permission.has_object_permission(viewer_delete, view, create_task(project)))

        ProjectMember.objects.create(project=project, user=viewer, role=ProjectMember.ROLE_CONTRIBUTOR)
        viewer_create, view = request(viewer, "POST", {"project": project.id}, "create")
        self.assertTrue(permission.has_permission(viewer_create, view))
        task = create_task(project)
        viewer_patch, view = request(viewer, "PATCH")
        self.assertTrue(permission.has_object_permission(viewer_patch, view, task))
        viewer_delete, view = request(viewer, "DELETE")
        self.assertFalse(permission.has_object_permission(viewer_delete, view, task))
        owner_delete, view = request(owner, "DELETE")
        self.assertTrue(permission.has_object_permission(owner_delete, view, task))


class ApiAuthorizationTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = create_user("api-owner")
        self.organization = create_organization("API Org", self.owner)
        self.workspace = create_workspace(self.organization, self.owner)

    def login(self, user, organization=None):
        self.client.force_login(user)
        organization = organization or self.organization
        session = self.client.session
        session["active_organization_id"] = organization.id
        session.save()

    def project_payload(self, **overrides):
        payload = {
            "workspace": self.workspace.id,
            "name": "Validation",
            "code": "VAL-1",
            "status": "active",
            "manager": self.owner.id,
            "color": "#4f7cff",
        }
        payload.update(overrides)
        return payload

    def test_project_list_rejects_foreign_organization_query(self):
        foreign_owner = create_user("foreign-owner")
        foreign_organization = create_organization("Foreign Org", foreign_owner)
        self.login(self.owner)

        response = self.client.get(reverse("api:project-list"), {"organization": foreign_organization.id})

        self.assertEqual(response.status_code, 403)

    def test_management_endpoints_require_privileged_roles(self):
        viewer = create_user("api-manager")
        add_member(self.organization, viewer, OrganizationMember.ROLE_VIEWER)
        self.login(viewer)
        invitee = create_user("api-invitee")

        responses = [
            self.client.post(
                reverse("api:organizationmember-list"),
                {"user_id": invitee.id, "role": OrganizationMember.ROLE_MEMBER},
                format="json",
            ),
            self.client.post(reverse("api:workspace-list"), {"name": "Blocked"}, format="json"),
            self.client.post(
                reverse("api:team-list"),
                {"workspace": self.workspace.id, "name": "Blocked"},
                format="json",
            ),
        ]

        self.assertTrue(all(response.status_code == 403 for response in responses))

    def test_organization_member_validation_and_invite_audit(self):
        admin = create_user("api-admin")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        invitee = create_user("api-new-member")

        duplicate = self.client.post(
            reverse("api:organizationmember-list"),
            {"user_id": self.owner.id, "role": OrganizationMember.ROLE_MEMBER},
            format="json",
        )
        owner_role = self.client.post(
            reverse("api:organizationmember-list"),
            {"user_id": invitee.id, "role": OrganizationMember.ROLE_OWNER},
            format="json",
        )
        invite = self.client.post(
            reverse("api:organizationmember-list"),
            {"user_id": invitee.id, "role": OrganizationMember.ROLE_MEMBER},
            format="json",
        )

        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(owner_role.status_code, 400)
        self.assertEqual(invite.status_code, 201, invite.data)
        self.assertTrue(AuditLog.objects.filter(action="member.invited").exists())
        self.assertTrue(TaskActivity.objects.filter(verb="invited member").exists())

    def test_owner_membership_cannot_be_changed_or_removed(self):
        admin = create_user("api-owner-guard")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        owner_membership = OrganizationMember.objects.get(organization=self.organization, user=self.owner)

        patch = self.client.patch(
            reverse("api:organizationmember-detail", args=[owner_membership.id]),
            {"role": OrganizationMember.ROLE_ADMIN},
            format="json",
        )
        delete = self.client.delete(reverse("api:organizationmember-detail", args=[owner_membership.id]))

        self.assertEqual(patch.status_code, 400)
        self.assertEqual(delete.status_code, 403)

    def test_team_serializer_rejects_cross_organization_users(self):
        admin = create_user("api-team-admin")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        foreign_owner = create_user("api-foreign-owner")
        foreign_organization = create_organization("Foreign Team Org", foreign_owner)
        foreign_workspace = create_workspace(foreign_organization, foreign_owner)
        outsider = create_user("api-team-outsider")

        foreign_workspace_response = self.client.post(
            reverse("api:team-list"),
            {"workspace": foreign_workspace.id, "name": "Blocked"},
            format="json",
        )
        foreign_lead_response = self.client.post(
            reverse("api:team-list"),
            {"workspace": self.workspace.id, "name": "Blocked", "lead": outsider.id},
            format="json",
        )
        foreign_member_response = self.client.post(
            reverse("api:team-list"),
            {"workspace": self.workspace.id, "name": "Blocked", "member_ids": [outsider.id]},
            format="json",
        )
        valid = self.client.post(
            reverse("api:team-list"),
            {
                "workspace": self.workspace.id,
                "name": "Delivery Team",
                "lead": admin.id,
                "member_ids": [self.owner.id],
            },
            format="json",
        )

        self.assertEqual(foreign_workspace_response.status_code, 400)
        self.assertEqual(foreign_lead_response.status_code, 400)
        self.assertEqual(foreign_member_response.status_code, 400)
        self.assertEqual(valid.status_code, 201, valid.data)
        self.assertTrue(AuditLog.objects.filter(action="team.created").exists())

    def test_project_serializer_validates_members_and_dates(self):
        admin = create_user("api-project-admin")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        outsider = create_user("api-project-outsider")
        today = timezone.localdate()

        bad_manager = self.client.post(
            reverse("api:project-list"),
            self.project_payload(manager=outsider.id),
            format="json",
        )
        bad_member = self.client.post(
            reverse("api:project-list"),
            self.project_payload(member_ids=[outsider.id]),
            format="json",
        )
        bad_dates = self.client.post(
            reverse("api:project-list"),
            self.project_payload(
                code="VAL-2",
                start_date=today.isoformat(),
                end_date=(today - timedelta(days=1)).isoformat(),
            ),
            format="json",
        )

        self.assertEqual(bad_manager.status_code, 400)
        self.assertEqual(bad_member.status_code, 400)
        self.assertEqual(bad_dates.status_code, 400)
        self.assertIn("end_date", bad_dates.data)

    def test_project_member_creation_and_reconciliation(self):
        admin = create_user("api-member-admin")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        project = create_project(self.organization, self.workspace, self.owner)
        member = create_user("api-project-member")
        add_member(self.organization, member)
        outsider = create_user("api-project-outsider")

        duplicate = self.client.post(
            reverse("api:project-members-nested", args=[project.id]),
            {"user_id": self.owner.id, "role": OrganizationMember.ROLE_VIEWER},
            format="json",
        )
        foreign = self.client.post(
            reverse("api:project-members-nested", args=[project.id]),
            {"user_id": outsider.id, "role": OrganizationMember.ROLE_VIEWER},
            format="json",
        )
        created = self.client.post(
            reverse("api:project-members-nested", args=[project.id]),
            {"user_id": member.id, "role": ProjectMember.ROLE_VIEWER},
            format="json",
        )
        added = self.client.patch(
            reverse("api:project-detail", args=[project.id]),
            {"member_ids": [member.id]},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(added.status_code, 200, added.data)
        self.assertTrue(ProjectMember.objects.filter(project=project, user=member).exists())

        removed = self.client.patch(
            reverse("api:project-detail", args=[project.id]),
            {"member_ids": []},
            format="json",
        )

        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(foreign.status_code, 400)
        self.assertEqual(removed.status_code, 200, removed.data)
        self.assertFalse(ProjectMember.objects.filter(project=project, user=member).exists())
        self.assertTrue(ProjectMember.objects.filter(project=project, user=self.owner).exists())

    def test_task_validation_status_activity_and_comments(self):
        admin = create_user("api-task-admin")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        project = create_project(self.organization, self.workspace, self.owner)
        foreign_owner = create_user("api-task-foreign-owner")
        foreign_organization = create_organization("Foreign Task Org", foreign_owner)
        foreign_workspace = create_workspace(foreign_organization, foreign_owner)
        foreign_project = create_project(foreign_organization, foreign_workspace, foreign_owner, code="FOR-1")
        foreign_milestone = Milestone.objects.create(project=foreign_project, title="Foreign", status="open")

        mismatched_milestone = self.client.post(
            reverse("api:task-list"),
            {"project": project.id, "title": "Bad milestone", "milestone": foreign_milestone.id},
            format="json",
        )
        task = create_task(project, status="todo")
        status_change = self.client.patch(
            reverse("api:task-detail", args=[task.id]),
            {"status": "in_progress"},
            format="json",
        )
        blank_comment = self.client.post(
            reverse("api:task-comments-nested", args=[task.id]),
            {"body": " "},
            format="json",
        )
        long_comment = self.client.post(
            reverse("api:task-comments-nested", args=[task.id]),
            {"body": "x" * 10001},
            format="json",
        )

        self.assertEqual(mismatched_milestone.status_code, 400)
        self.assertEqual(status_change.status_code, 200, status_change.data)
        activity = TaskActivity.objects.get(verb="changed task status", task=task)
        self.assertEqual(activity.metadata, {"from": "todo", "to": "in_progress"})
        self.assertEqual(blank_comment.status_code, 400)
        self.assertEqual(long_comment.status_code, 201, long_comment.data)
        self.assertEqual(len(long_comment.data["body"]), 10000)

    def test_time_entry_validation_and_owner_deletion(self):
        admin = create_user("api-time-admin")
        add_member(self.organization, admin, OrganizationMember.ROLE_ADMIN)
        self.login(admin)
        project = create_project(self.organization, self.workspace, self.owner)
        task = create_task(project)
        viewer = create_user("api-time-viewer")
        add_member(self.organization, viewer, OrganizationMember.ROLE_VIEWER)
        foreign_owner = create_user("api-time-foreign-owner")
        foreign_organization = create_organization("Foreign Time Org", foreign_owner)
        foreign_workspace = create_workspace(foreign_organization, foreign_owner)
        foreign_project = create_project(foreign_organization, foreign_workspace, foreign_owner, code="TIM-1")
        foreign_task = create_task(foreign_project)
        now = timezone.now()

        def payload(task_id):
            return {
                "task": task_id,
                "description": "Implementation",
                "started_at": now.isoformat(),
                "ended_at": (now + timedelta(hours=1)).isoformat(),
            }

        foreign = self.client.post(reverse("api:timeentry-list"), payload(foreign_task.id), format="json")
        self.login(viewer)
        unauthorized = self.client.post(reverse("api:timeentry-list"), payload(task.id), format="json")
        self.assertEqual(foreign.status_code, 400)
        self.assertEqual(unauthorized.status_code, 400)

        entry = TimeEntry.objects.create(
            task=task,
            user=admin,
            description="Implementation",
            started_at=now,
            ended_at=now + timedelta(hours=1),
            duration_seconds=3600,
        )
        self.login(viewer)
        scoped = self.client.delete(reverse("api:timeentry-detail", args=[entry.id]))
        self.login(admin)
        allowed = self.client.delete(reverse("api:timeentry-detail", args=[entry.id]))
        self.assertEqual(scoped.status_code, 404)
        self.assertEqual(allowed.status_code, 204)

    def test_analytics_rejects_foreign_project(self):
        self.login(self.owner)
        foreign_owner = create_user("api-analytics-foreign-owner")
        foreign_organization = create_organization("Foreign Analytics Org", foreign_owner)
        foreign_workspace = create_workspace(foreign_organization, foreign_owner)
        foreign_project = create_project(foreign_organization, foreign_workspace, foreign_owner, code="ANA-1")

        response = self.client.get(reverse("api:analytics-overview"), {"project": foreign_project.id})

        self.assertEqual(response.status_code, 403)
