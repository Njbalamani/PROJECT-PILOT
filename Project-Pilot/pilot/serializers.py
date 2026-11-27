"""DRF serializers with organization-aware validation."""

from __future__ import annotations

from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers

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
    User,
    Workspace,
)
from .permissions import can_edit_task
from .services import audit, create_attachment, create_project, extract_mentions, log_activity


class UserSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "job_title", "avatar_url"]
        read_only_fields = fields

    def get_avatar_url(self, obj: User) -> str | None:
        return obj.avatar.url if obj.avatar else None


class OrganizationMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.all(), write_only=True)
    organization = serializers.PrimaryKeyRelatedField(read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = OrganizationMember
        fields = ["id", "organization", "user", "user_id", "role", "role_label", "title", "created_at"]
        read_only_fields = ["id", "organization", "user", "role_label", "created_at"]

    def validate_user_id(self, user):
        organization = self.context["view"].organization
        if OrganizationMember.objects.filter(organization=organization, user=user).exists():
            raise serializers.ValidationError("This user is already a member of the organization.")
        return user

    def validate_role(self, value):
        if value == OrganizationMember.ROLE_OWNER:
            raise serializers.ValidationError("The owner role cannot be assigned through the API.")
        return value

    def validate(self, attrs):
        if (
            self.instance
            and self.instance.role == OrganizationMember.ROLE_OWNER
            and attrs.get("role", OrganizationMember.ROLE_OWNER) != OrganizationMember.ROLE_OWNER
        ):
            raise serializers.ValidationError("The organization owner role cannot be changed.")
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        organization = self.context["view"].organization
        validated_data["organization"] = organization
        validated_data["invited_by"] = request.user
        member = super().create(validated_data)
        log_activity(
            organization,
            request.user,
            "invited member",
            f"Invited {member.user.get_full_name()} as {member.get_role_display()}",
            metadata={"user_id": member.user_id, "role": member.role},
        )
        audit(request, organization, "member.invited", "OrganizationMember", member.id, {"role": member.role})
        return member


class OrganizationSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    owner_name = serializers.CharField(source="owner.get_full_name", read_only=True)
    member_count = serializers.SerializerMethodField()
    project_count = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "website",
            "owner",
            "owner_name",
            "member_count",
            "project_count",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "owner",
            "owner_name",
            "member_count",
            "project_count",
            "role",
            "created_at",
            "updated_at",
        ]

    def get_member_count(self, obj: Organization) -> int:
        return obj.memberships.count()

    def get_project_count(self, obj: Organization) -> int:
        return obj.projects.count()

    def get_role(self, obj: Organization) -> str | None:
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        membership = OrganizationMember.objects.filter(organization=obj, user=request.user).first()
        return membership.role if membership else None

    def create(self, validated_data):
        request = self.context["request"]
        organization = Organization(owner=request.user, **validated_data)
        organization.full_clean()
        organization.save()
        OrganizationMember.objects.create(
            organization=organization, user=request.user, role=OrganizationMember.ROLE_OWNER
        )
        request.session["active_organization_id"] = organization.id
        audit(request, organization, "organization.created", "Organization", organization.id)
        return organization

    def update(self, instance, validated_data):
        request = self.context["request"]
        before = {field: getattr(instance, field) for field in validated_data}
        organization = super().update(instance, validated_data)
        after = {field: getattr(organization, field) for field in validated_data}
        audit(
            request,
            organization,
            "organization.updated",
            "Organization",
            organization.id,
            {"before": before, "after": after},
        )
        return organization


class WorkspaceSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    project_count = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = [
            "id",
            "organization",
            "organization_name",
            "name",
            "slug",
            "description",
            "is_active",
            "project_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "organization_name",
            "slug",
            "project_count",
            "created_at",
            "updated_at",
        ]

    def get_project_count(self, obj: Workspace) -> int:
        return obj.projects.count()

    def create(self, validated_data):
        request = self.context["request"]
        validated_data["organization"] = self.context["view"].organization
        validated_data["created_by"] = request.user
        workspace = super().create(validated_data)
        audit(request, workspace.organization, "workspace.created", "Workspace", workspace.id)
        return workspace


class TeamSerializer(serializers.ModelSerializer):
    workspace = serializers.PrimaryKeyRelatedField(queryset=Workspace.objects.all())
    lead = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    members = UserSerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        source="members", queryset=User.objects.all(), many=True, write_only=True, required=False
    )
    workspace_name = serializers.CharField(source="workspace.name", read_only=True)

    class Meta:
        model = Team
        fields = [
            "id",
            "workspace",
            "workspace_name",
            "name",
            "description",
            "lead",
            "members",
            "member_ids",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "workspace_name", "members", "created_at", "updated_at"]

    def validate_workspace(self, workspace):
        if workspace.organization_id != self.context["view"].organization.id:
            raise serializers.ValidationError("Workspace must belong to the active organization.")
        return workspace

    def validate_lead(self, user):
        if (
            user
            and not OrganizationMember.objects.filter(
                organization=self.context["view"].organization, user=user
            ).exists()
        ):
            raise serializers.ValidationError("The team lead must be an organization member.")
        return user

    def validate_member_ids(self, users):
        organization = self.context["view"].organization
        valid_ids = set(OrganizationMember.objects.filter(organization=organization).values_list("user_id", flat=True))
        if any(user.id not in valid_ids for user in users):
            raise serializers.ValidationError("All team members must belong to the active organization.")
        return users

    def create(self, validated_data):
        request = self.context["request"]
        team = super().create(validated_data)
        audit(request, team.organization, "team.created", "Team", team.id)
        return team


class ProjectSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(read_only=True)
    workspace = serializers.PrimaryKeyRelatedField(queryset=Workspace.objects.all())
    manager = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    manager_name = serializers.CharField(source="manager.get_full_name", read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, write_only=True, required=False
    )
    project_members = serializers.SerializerMethodField()
    progress = serializers.IntegerField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    task_count = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "organization",
            "workspace",
            "name",
            "code",
            "description",
            "objectives",
            "status",
            "status_label",
            "priority",
            "manager",
            "manager_name",
            "member_ids",
            "project_members",
            "start_date",
            "end_date",
            "color",
            "progress",
            "is_overdue",
            "task_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "manager_name",
            "project_members",
            "progress",
            "is_overdue",
            "status_label",
            "task_count",
            "created_at",
            "updated_at",
        ]

    def get_task_count(self, obj: Project) -> int:
        return obj.tasks.count()

    def get_project_members(self, obj: Project) -> list[dict]:
        return [
            {
                "id": member.id,
                "username": member.user.username,
                "name": member.user.get_full_name(),
                "role": member.role,
            }
            for member in obj.project_members.select_related("user")
        ]

    def validate_workspace(self, workspace):
        if workspace.organization_id != self.context["view"].organization.id:
            raise serializers.ValidationError("Workspace must belong to the active organization.")
        return workspace

    def validate_manager(self, user):
        self.validate_org_user(user)
        return user

    def validate_member_ids(self, users):
        for user in users:
            self.validate_org_user(user)
        return users

    def validate_org_user(self, user):
        if (
            user
            and not OrganizationMember.objects.filter(
                organization=self.context["view"].organization, user=user
            ).exists()
        ):
            raise serializers.ValidationError("Project users must be members of the active organization.")

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date must be on or after the start date."})
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        members = validated_data.pop("member_ids", [])
        project = Project(
            organization=self.context["view"].organization,
            created_by=request.user,
            **validated_data,
        )
        project.full_clean()
        project.save()
        return create_project(project, request.user, members)

    def update(self, instance, validated_data):
        request = self.context["request"]
        members = validated_data.pop("member_ids", None)
        project = super().update(instance, validated_data)
        if members is not None:
            keep = {user.id for user in members}
            if project.manager_id:
                keep.add(project.manager_id)
            if project.created_by_id:
                keep.add(project.created_by_id)
            for user in members:
                ProjectMember.objects.get_or_create(
                    project=project, user=user, defaults={"role": ProjectMember.ROLE_CONTRIBUTOR}
                )
            ProjectMember.objects.filter(project=project).exclude(user_id__in=keep).delete()
        audit(request, project.organization, "project.updated", "Project", project.id)
        return project


class ProjectMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.all(), write_only=True)

    class Meta:
        model = ProjectMember
        fields = ["id", "project", "user", "user_id", "role", "created_at"]
        read_only_fields = ["id", "project", "user", "created_at"]

    def validate_user_id(self, user):
        project = self.context["view"].project
        if ProjectMember.objects.filter(project=project, user=user).exists():
            raise serializers.ValidationError("User is already a project member.")
        if not OrganizationMember.objects.filter(organization=project.organization, user=user).exists():
            raise serializers.ValidationError("User must belong to the project organization.")
        return user

    def create(self, validated_data):
        validated_data["project"] = self.context["view"].project
        return super().create(validated_data)


class MilestoneSerializer(serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = Milestone
        fields = [
            "id",
            "project",
            "project_name",
            "title",
            "description",
            "due_date",
            "status",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project_name", "completed_at", "created_at", "updated_at"]

    def validate_project(self, project):
        if project.organization_id != self.context["view"].organization.id:
            raise serializers.ValidationError("Project must belong to the active organization.")
        return project

    def validate(self, attrs):
        if "status" in attrs:
            attrs["completed_at"] = timezone.now() if attrs["status"] == Milestone.STATUS_COMPLETED else None
        return attrs


class TaskSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(read_only=True)
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    milestone = serializers.PrimaryKeyRelatedField(queryset=Milestone.objects.all(), allow_null=True, required=False)
    assignee = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    reporter = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    assignee_name = serializers.CharField(source="assignee.get_full_name", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    actual_hours = serializers.CharField(read_only=True)
    comment_count = serializers.SerializerMethodField()
    attachment_count = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "organization",
            "project",
            "project_name",
            "milestone",
            "title",
            "description",
            "status",
            "status_label",
            "priority",
            "priority_label",
            "assignee",
            "assignee_name",
            "reporter",
            "due_date",
            "estimate_hours",
            "position",
            "labels",
            "is_overdue",
            "actual_hours",
            "comment_count",
            "attachment_count",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "project_name",
            "status_label",
            "priority_label",
            "assignee_name",
            "is_overdue",
            "actual_hours",
            "comment_count",
            "attachment_count",
            "completed_at",
            "created_at",
            "updated_at",
        ]

    def get_comment_count(self, obj: Task) -> int:
        return obj.comments.count()

    def get_attachment_count(self, obj: Task) -> int:
        return obj.attachments.count()

    def validate_project(self, project):
        if project.organization_id != self.context["view"].organization.id:
            raise serializers.ValidationError("Project must belong to the active organization.")
        return project

    def validate_org_user(self, user):
        if (
            user
            and not OrganizationMember.objects.filter(
                organization=self.context["view"].organization, user=user
            ).exists()
        ):
            raise serializers.ValidationError("User must belong to the active organization.")

    def validate_assignee(self, user):
        self.validate_org_user(user)
        return user

    def validate_reporter(self, user):
        self.validate_org_user(user)
        return user

    def validate(self, attrs):
        project = attrs.get("project", getattr(self.instance, "project", None))
        milestone = attrs.get("milestone", getattr(self.instance, "milestone", None))
        if milestone and project and milestone.project_id != project.id:
            raise serializers.ValidationError({"milestone": "Milestone must belong to the selected project."})
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        validated_data.setdefault("reporter", request.user)
        validated_data["organization"] = validated_data["project"].organization
        return super().create(validated_data)

    def update(self, instance, validated_data):
        previous_status = instance.status
        task = super().update(instance, validated_data)
        new_status = validated_data.get("status", previous_status)
        if new_status != previous_status:
            log_activity(
                task.organization,
                self.context["request"].user,
                "changed task status",
                f"“{task.title}” moved from {dict(Task.STATUSES)[previous_status]} "
                f"to {dict(Task.STATUSES)[new_status]}",
                project=task.project,
                task=task,
                metadata={"from": previous_status, "to": new_status},
            )
        return task


class TaskCommentSerializer(serializers.ModelSerializer):
    author = UserSerializer(read_only=True)
    task = serializers.PrimaryKeyRelatedField(read_only=True)
    mentions = serializers.SerializerMethodField()

    class Meta:
        model = TaskComment
        fields = ["id", "task", "author", "body", "mentions", "created_at", "updated_at"]
        read_only_fields = ["id", "task", "author", "mentions", "created_at", "updated_at"]

    def get_mentions(self, obj: TaskComment) -> list[dict]:
        users = User.objects.filter(id__in=obj.mentions or [])
        return [{"id": user.id, "username": user.username, "name": user.get_full_name()} for user in users]

    def validate_body(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Comment must contain at least two characters.")
        return value[:10000]

    def create(self, validated_data):
        task = self.context["view"].task
        validated_data["task"] = task
        validated_data["author"] = self.context["request"].user
        validated_data["mentions"] = [user.id for user in extract_mentions(validated_data["body"], task.organization)]
        return super().create(validated_data)


class TaskAttachmentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
    uploader = UserSerializer(read_only=True)
    url = serializers.SerializerMethodField()
    task = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = TaskAttachment
        fields = [
            "id",
            "task",
            "uploader",
            "file",
            "url",
            "original_name",
            "content_type",
            "size_bytes",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "task",
            "uploader",
            "url",
            "original_name",
            "content_type",
            "size_bytes",
            "created_at",
        ]

    def get_url(self, obj: TaskAttachment) -> str:
        path = reverse("attachment-download", args=[obj.id])
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def create(self, validated_data):
        request = self.context["request"]
        try:
            return create_attachment(self.context["view"].task, request.user, validated_data["file"])
        except ValueError as exc:
            raise serializers.ValidationError({"file": str(exc)}) from exc


class TimeEntrySerializer(serializers.ModelSerializer):
    task = serializers.PrimaryKeyRelatedField(queryset=Task.objects.all())
    user = UserSerializer(read_only=True)
    duration = serializers.CharField(read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)

    class Meta:
        model = TimeEntry
        fields = [
            "id",
            "task",
            "task_title",
            "user",
            "description",
            "started_at",
            "ended_at",
            "duration",
            "duration_seconds",
            "is_running",
            "billable",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "duration", "task_title", "is_running", "created_at", "updated_at"]

    def validate_task(self, task):
        if task.organization_id != self.context["view"].organization.id:
            raise serializers.ValidationError("Task must belong to the active organization.")
        if not can_edit_task(self.context["request"].user, task):
            raise serializers.ValidationError("You cannot log time on this task.")
        return task

    def validate(self, attrs):
        started_at = attrs.get("started_at", getattr(self.instance, "started_at", None))
        ended_at = attrs.get("ended_at", getattr(self.instance, "ended_at", None))
        if ended_at and started_at and ended_at < started_at:
            raise serializers.ValidationError({"ended_at": "End time must be after the start time."})
        attrs["duration_seconds"] = (
            max(0, int((ended_at - started_at).total_seconds())) if ended_at and started_at else 0
        )
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        validated_data["user"] = request.user
        if validated_data.get("ended_at") and not validated_data.get("duration_seconds"):
            validated_data["duration_seconds"] = int(
                (validated_data["ended_at"] - validated_data["started_at"]).total_seconds()
            )
        return super().create(validated_data)


class NotificationSerializer(serializers.ModelSerializer):
    actor = UserSerializer(read_only=True)
    is_read = serializers.BooleanField(read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "recipient",
            "organization",
            "actor",
            "kind",
            "title",
            "body",
            "link",
            "payload",
            "is_read",
            "read_at",
            "created_at",
        ]
        read_only_fields = fields


class TaskActivitySerializer(serializers.ModelSerializer):
    actor = UserSerializer(read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True, allow_null=True)
    task_title = serializers.CharField(source="task.title", read_only=True, allow_null=True)

    class Meta:
        model = TaskActivity
        fields = [
            "id",
            "organization",
            "project",
            "project_name",
            "task",
            "task_title",
            "actor",
            "verb",
            "description",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields


class ProjectReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectReport
        fields = [
            "id",
            "project",
            "generated_by",
            "title",
            "period_start",
            "period_end",
            "metrics",
            "summary",
            "created_at",
        ]
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor = UserSerializer(read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "organization",
            "actor",
            "action",
            "entity_type",
            "object_id",
            "changes",
            "ip_address",
            "user_agent",
            "created_at",
        ]
        read_only_fields = fields
