"""Shared helpers for ProjectPilot tests."""

from django.contrib.auth import get_user_model

from pilot.models import Organization, OrganizationMember, Project, ProjectMember, Task, Workspace

User = get_user_model()


def create_user(username: str, password: str = "StrongPassw0rd!", **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=password, **kwargs)


def create_organization(name: str, owner):
    organization = Organization.objects.create(name=name, owner=owner)
    OrganizationMember.objects.create(organization=organization, user=owner, role=OrganizationMember.ROLE_OWNER)
    return organization


def add_member(organization, user, role=OrganizationMember.ROLE_MEMBER):
    return OrganizationMember.objects.create(organization=organization, user=user, role=role)


def create_workspace(organization, created_by, name="Delivery"):
    return Workspace.objects.create(organization=organization, created_by=created_by, name=name)


def create_project(organization, workspace, created_by, code="PP-1", name="Atlas", **extra):
    project = Project.objects.create(
        organization=organization,
        workspace=workspace,
        code=code,
        name=name,
        created_by=created_by,
        manager=created_by,
        status=Project.STATUS_ACTIVE,
        **extra,
    )
    ProjectMember.objects.create(project=project, user=created_by, role=ProjectMember.ROLE_MANAGER)
    return project


def create_task(project, title="Implement API", **extra):
    return Task.objects.create(
        organization=project.organization,
        project=project,
        title=title,
        reporter=project.created_by,
        **extra,
    )
