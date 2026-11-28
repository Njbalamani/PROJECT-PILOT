"""Smoke tests that render every major premium UI page."""

import atexit
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from pilot.models import ProjectMember
from pilot.services import create_attachment
from pilot.tests.factories import (
    create_organization,
    create_project,
    create_task,
    create_user,
    create_workspace,
)

TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="projectpilot-tests-")
atexit.register(shutil.rmtree, TEST_MEDIA_ROOT, True)


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class WebPageTests(TestCase):
    def setUp(self):
        self.user = create_user("webowner", first_name="Web")
        self.organization = create_organization("Web Org", self.user)
        self.workspace = create_workspace(self.organization, self.user)
        self.project = create_project(self.organization, self.workspace, self.user)
        ProjectMember.objects.get_or_create(
            project=self.project, user=self.user, defaults={"role": ProjectMember.ROLE_MANAGER}
        )
        self.task = create_task(self.project, title="Render check")
        self.client.force_login(self.user)

    def test_public_pages(self):
        self.client.logout()
        for name in ("home", "login", "signup", "health", "robots"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("health")).json()["status"], "ok")
        self.assertIn("Disallow: /admin/", self.client.get(reverse("robots")).content.decode())

    def test_security_headers_present(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Referrer-Policy"], "same-origin")
        self.assertEqual(response.headers["Cross-Origin-Opener-Policy"], "same-origin")

    def test_request_id_header_is_echoed(self):
        response = self.client.get(reverse("health"), HTTP_X_REQUEST_ID="trace-123")
        self.assertEqual(response.headers["X-Request-ID"], "trace-123")
        generated = self.client.get(reverse("health"))
        self.assertTrue(generated.headers["X-Request-ID"])

    def test_authenticated_pages_render_with_live_data(self):
        urls = [
            reverse("dashboard"),
            reverse("organization-list"),
            reverse("organization-detail", args=[self.organization.id]),
            reverse("project-list"),
            reverse("project-create"),
            reverse("project-detail", args=[self.project.id]),
            reverse("board", args=[self.project.id]),
            reverse("task-create", args=[self.project.id]),
            reverse("task-detail", args=[self.task.id]),
            reverse("task-edit", args=[self.task.id]),
            reverse("milestone-create", args=[self.project.id]),
            reverse("collaboration", args=[self.project.id]),
            reverse("time-tracking"),
            reverse("assistant", args=[self.project.id]),
            reverse("analytics"),
            reverse("notifications"),
            reverse("activity"),
            reverse("reports"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, url)

    def test_attachment_download_requires_authentication(self):
        attachment = create_attachment(
            self.task,
            self.user,
            SimpleUploadedFile("brief.txt", b"Project brief", content_type="text/plain"),
        )
        url = reverse("attachment-download", args=[attachment.id])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"Project brief")
        self.client.logout()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
