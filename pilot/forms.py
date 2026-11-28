"""Django forms for the server-rendered enterprise UI."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction

from .models import (
    Milestone,
    Organization,
    OrganizationMember,
    Project,
    Task,
    TaskAttachment,
    TaskComment,
    Team,
    TimeEntry,
    Workspace,
)
from .services import create_project

User = get_user_model()


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} form-control".strip()


class SignInForm(StyledFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs["placeholder"] = "Username"
        self.fields["password"].widget.attrs["placeholder"] = "Password"


class SignUpForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    organization_name = forms.CharField(max_length=150, label="Organization name")

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "organization_name",
            "password1",
            "password2",
        ]

    def clean_organization_name(self):
        name = self.cleaned_data["organization_name"].strip()
        if Organization.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError("An organization with this name already exists.")
        return name

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=commit)
        organization = Organization.objects.create(
            name=self.cleaned_data["organization_name"],
            owner=user,
            description="Created during account setup.",
        )
        OrganizationMember.objects.create(organization=organization, user=user, role=OrganizationMember.ROLE_OWNER)
        return user


class OrganizationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["name", "description", "website"]


class WorkspaceForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Workspace
        fields = ["name", "description"]


class TeamForm(StyledFormMixin, forms.ModelForm):
    members = forms.ModelMultipleChoiceField(queryset=User.objects.none(), required=False)

    class Meta:
        model = Team
        fields = ["workspace", "name", "description", "lead", "members"]

    def __init__(self, organization, *args, **kwargs):
        super().__init__(*args, **kwargs)
        users = User.objects.filter(organization_memberships__organization=organization).distinct()
        self.fields["members"].queryset = users
        self.fields["lead"].queryset = users
        self.fields["workspace"].queryset = Workspace.objects.filter(organization=organization)


class ProjectForm(StyledFormMixin, forms.ModelForm):
    members = forms.ModelMultipleChoiceField(queryset=User.objects.none(), required=False)

    class Meta:
        model = Project
        fields = [
            "workspace",
            "name",
            "code",
            "description",
            "objectives",
            "status",
            "priority",
            "manager",
            "members",
            "start_date",
            "end_date",
            "color",
        ]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "color": forms.TextInput(attrs={"type": "color"}),
            "description": forms.Textarea(attrs={"rows": 3}),
            "objectives": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, organization, *args, **kwargs):
        super().__init__(*args, **kwargs)
        users = User.objects.filter(organization_memberships__organization=organization).distinct()
        self.fields["members"].queryset = users
        self.fields["manager"].queryset = users
        self.fields["workspace"].queryset = Workspace.objects.filter(organization=organization)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("start_date") and cleaned.get("end_date") and cleaned["end_date"] < cleaned["start_date"]:
            self.add_error("end_date", "End date must be on or after the start date.")
        return cleaned

    def save(self, commit=True):
        is_new = self.instance._state.adding
        project = super().save(commit=False)
        if is_new:
            if hasattr(self, "_request_organization"):
                project.organization = self._request_organization
            project.created_by = self._request_user
        if commit:
            project.save()
            self.save_m2m()
            if is_new:
                create_project(project, self._request_user, list(self.cleaned_data.get("members", [])))
        return project


class MilestoneForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ["title", "description", "due_date", "status"]
        widgets = {"due_date": forms.DateInput(attrs={"type": "date"})}


class TaskForm(StyledFormMixin, forms.ModelForm):
    labels = forms.CharField(required=False, help_text="Comma-separated labels")

    class Meta:
        model = Task
        fields = [
            "project",
            "milestone",
            "title",
            "description",
            "status",
            "priority",
            "assignee",
            "due_date",
            "estimate_hours",
            "labels",
        ]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, organization, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.filter(organization=organization)
        self.fields["milestone"].queryset = Milestone.objects.filter(project__organization=organization)
        self.fields["assignee"].queryset = User.objects.filter(
            organization_memberships__organization=organization
        ).distinct()

    def clean_labels(self):
        return [item.strip() for item in self.cleaned_data["labels"].split(",") if item.strip()][:10]


class CommentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TaskComment
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 3, "placeholder": "Write a comment; use @username to mention"})
        }


class AttachmentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TaskAttachment
        fields = ["file"]


class TimeEntryForm(StyledFormMixin, forms.ModelForm):
    started_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )
    ended_at = forms.DateTimeField(
        required=False,
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )

    class Meta:
        model = TimeEntry
        fields = ["description", "started_at", "ended_at", "billable"]
