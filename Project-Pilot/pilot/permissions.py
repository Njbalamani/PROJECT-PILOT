"""Role and organization isolation helpers plus DRF permission classes."""

from rest_framework.permissions import BasePermission

from .models import OrganizationMember, ProjectMember
from .utils import parse_id


def organization_role(user, organization) -> str | None:
    if not user or not user.is_authenticated or organization is None:
        return None
    return (
        OrganizationMember.objects.filter(user=user, organization=organization).values_list("role", flat=True).first()
    )


def can_manage_organization(user, organization) -> bool:
    return organization_role(user, organization) in OrganizationMember.PRIVILEGED_ROLES


def is_organization_admin(user, organization) -> bool:
    return organization_role(user, organization) in {
        OrganizationMember.ROLE_OWNER,
        OrganizationMember.ROLE_ADMIN,
    }


def project_role(user, project) -> str | None:
    if not user or not user.is_authenticated or project is None:
        return None
    return ProjectMember.objects.filter(user=user, project=project).values_list("role", flat=True).first()


def can_manage_project(user, project) -> bool:
    if project is None:
        return False
    if can_manage_organization(user, project.organization):
        return True
    return project_role(user, project) == ProjectMember.ROLE_MANAGER


def can_edit_task(user, task) -> bool:
    if task is None:
        return False
    if can_manage_project(user, task.project):
        return True
    role = project_role(user, task.project)
    if role == ProjectMember.ROLE_CONTRIBUTOR:
        return True
    return user in {task.assignee, task.reporter}


def can_view_project(user, project) -> bool:
    if project is None or not user.is_authenticated:
        return False
    return bool(organization_role(user, project.organization))


def can_view_task(user, task) -> bool:
    return bool(task and can_view_project(user, task.project))


class IsOrganizationMember(BasePermission):
    """Require an active organization membership with the requested role."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        organization = getattr(view, "organization", None) or getattr(request, "organization", None)
        if organization is None:
            return False
        role = organization_role(request.user, organization)
        if role is None:
            return False
        return role in getattr(view, "required_roles", OrganizationMember.ROLE_VALUES)

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class OrganizationPermission(IsOrganizationMember):
    required_roles = OrganizationMember.ROLE_VALUES

    def has_object_permission(self, request, view, obj):
        role = organization_role(request.user, obj)
        if role is None:
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        if request.method == "DELETE":
            return role in {OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN}
        return role in OrganizationMember.PRIVILEGED_ROLES


class ProjectPermission(IsOrganizationMember):
    def has_permission(self, request, view):
        allowed = super().has_permission(request, view)
        if not allowed or request.method in ("GET", "HEAD", "OPTIONS"):
            return allowed
        organization = getattr(view, "organization", None) or getattr(request, "organization", None)
        return can_manage_organization(request.user, organization)

    def has_object_permission(self, request, view, obj):
        if not can_view_project(request.user, obj):
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        if request.method == "DELETE":
            return is_organization_admin(request.user, obj.organization) or (
                project_role(request.user, obj) == ProjectMember.ROLE_MANAGER
            )
        return can_manage_project(request.user, obj)


class MilestonePermission(IsOrganizationMember):
    def has_permission(self, request, view):
        allowed = super().has_permission(request, view)
        if not allowed or request.method in ("GET", "HEAD", "OPTIONS"):
            return allowed
        organization = getattr(view, "organization", None) or getattr(request, "organization", None)
        if can_manage_organization(request.user, organization):
            return True
        if getattr(view, "action", None) == "create":
            project_id = parse_id(request.data.get("project") or view.kwargs.get("project_pk"))
            return ProjectMember.objects.filter(
                user=request.user,
                project_id=project_id,
                project__organization=organization,
                role=ProjectMember.ROLE_MANAGER,
            ).exists()
        return True

    def has_object_permission(self, request, view, obj):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return self.has_permission(request, view)
        return can_manage_project(request.user, obj.project)


class TaskPermission(IsOrganizationMember):
    def has_permission(self, request, view):
        allowed = super().has_permission(request, view)
        if not allowed or request.method in ("GET", "HEAD", "OPTIONS"):
            return allowed
        organization = getattr(view, "organization", None) or getattr(request, "organization", None)
        if can_manage_organization(request.user, organization):
            return True
        if getattr(view, "action", None) == "create":
            project_id = parse_id(request.data.get("project"))
            return ProjectMember.objects.filter(
                user=request.user,
                project_id=project_id,
                project__organization=organization,
            ).exists()
        return True

    def has_object_permission(self, request, view, obj):
        if not can_view_task(request.user, obj):
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        if request.method == "DELETE":
            return can_manage_project(request.user, obj.project)
        return can_edit_task(request.user, obj)
