"""Tests for organization onboarding and isolation."""

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from pilot.models import Organization, OrganizationMember, User
from pilot.tests.factories import create_organization, create_user, create_workspace


class OrganizationTests(TestCase):
    def setUp(self):
        self.user = create_user("owner")
        self.client = APIClient()
        self.client.force_login(self.user)

    def test_signup_creates_organization_and_owner_membership(self):
        self.client.logout()
        response = self.client.post(
            reverse("signup"),
            {
                "username": "newowner",
                "email": "newowner@example.com",
                "organization_name": "Aurora Labs",
                "password1": "VeryStrongPass123!",
                "password2": "VeryStrongPass123!",
            },
        )
        self.assertEqual(response.status_code, 302)
        organization = Organization.objects.get(name="Aurora Labs")
        self.assertEqual(organization.owner.username, "newowner")
        self.assertTrue(
            OrganizationMember.objects.filter(
                organization=organization, user__username="newowner", role=OrganizationMember.ROLE_OWNER
            ).exists()
        )

    def test_authenticated_user_can_list_own_organizations_only(self):
        mine = create_organization("Mine", self.user)
        other_owner = create_user("other")
        create_organization("Other", other_owner)
        response = self.client.get(reverse("api:organization-list"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        rows = payload["results"] if isinstance(payload, dict) else payload
        self.assertEqual([row["name"] for row in rows], [mine.name])

    def test_switch_organization_requires_membership(self):
        organization = create_organization("Mine", self.user)
        response = self.client.post(
            reverse("api:switch-organization"), {"organization_id": organization.id}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session["active_organization_id"], organization.id)

        foreign = Organization.objects.create(name="Foreign", owner=create_user("foreign"))
        response = self.client.post(reverse("api:switch-organization"), {"organization_id": foreign.id}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_workspace_is_scoped_to_active_organization(self):
        organization = create_organization("Mine", self.user)
        response = self.client.post(
            reverse("api:workspace-list"), {"name": "Platform", "description": "Core delivery"}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["organization"], organization.id)
        self.assertTrue(create_workspace(organization, self.user, "Ops"))

    def test_user_without_organization_is_sent_to_creation(self):
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, reverse("organization-create"), fetch_redirect_response=False)

    def test_signin_rejects_external_next_url(self):
        self.client.logout()
        user = create_user("redirect-target")
        response = self.client.post(
            f"{reverse('login')}?next=https://evil.example",
            {"username": user.username, "password": "StrongPassw0rd!"},
        )
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    def test_duplicate_signup_organization_name_is_rejected(self):
        self.client.logout()
        other = create_user("existing-owner")
        create_organization("Aurora Labs", other)
        response = self.client.post(
            reverse("signup"),
            {
                "username": "newowner2",
                "email": "newowner2@example.com",
                "organization_name": "aurora labs",
                "password1": "VeryStrongPass123!",
                "password2": "VeryStrongPass123!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newowner2").exists())
        self.assertEqual(Organization.objects.filter(name="Aurora Labs").count(), 1)
