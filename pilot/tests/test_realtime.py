"""Tests for the assistant, scheduled jobs, and real-time streams."""

from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync, sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from pilot.consumers import BoardConsumer
from pilot.models import Notification, ProjectReport, Task
from pilot.services import board_group, move_task
from pilot.tasks import generate_weekly_project_reports, scan_overdue_tasks
from pilot.tests.factories import (
    add_member,
    create_organization,
    create_project,
    create_task,
    create_user,
    create_workspace,
)
from projectpilot.asgi import application


class AssistantAndScheduledTests(TestCase):
    def setUp(self):
        self.owner = create_user("owner")
        self.member = create_user("member")
        self.organization = create_organization("Predict Co", self.owner)
        add_member(self.organization, self.member)
        self.workspace = create_workspace(self.organization, self.owner)
        self.project = create_project(
            self.organization,
            self.workspace,
            self.owner,
            end_date=date.today() + timedelta(days=3),
        )
        self.client = APIClient()
        self.client.force_login(self.owner)

    def test_assistant_labels_predictions_and_reports_real_risk(self):
        create_task(
            self.project,
            title="Overdue delivery",
            assignee=self.member,
            priority="urgent",
            due_date=date.today() - timedelta(days=1),
            estimate_hours="12.00",
        )
        response = self.client.get(reverse("api:assistant-insights", args=[self.project.id]))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("predictions", data)
        self.assertTrue(data["predictions"])
        self.assertTrue(all(item["label"] == "Prediction" for item in data["predictions"]))
        self.assertEqual(data["data_points"]["overdue_tasks"], 1)
        self.assertIn("Prediction", data["schedule_risk"]["title"])

    def test_assistant_is_not_available_to_other_organizations(self):
        foreign_owner = create_user("foreign")
        foreign_org = create_organization("Other", foreign_owner)
        foreign_ws = create_workspace(foreign_org, foreign_owner)
        foreign_project = create_project(foreign_org, foreign_ws, foreign_owner, code="OTH-1", name="Other")
        response = self.client.get(reverse("api:assistant-insights", args=[foreign_project.id]))
        self.assertEqual(response.status_code, 403)

    def test_overdue_scan_creates_notification_once_per_day(self):
        create_task(self.project, title="Late", assignee=self.member, due_date=date.today() - timedelta(days=1))
        result = scan_overdue_tasks()
        self.assertEqual(result["overdue_notifications_created"], 1)
        self.assertEqual(scan_overdue_tasks()["overdue_notifications_created"], 0)
        self.assertTrue(Notification.objects.filter(recipient=self.member, kind=Notification.KIND_DEADLINE).exists())

    def test_weekly_reports_are_generated_from_metrics(self):
        create_task(self.project, title="Work", status=Task.STATUS_COMPLETED)
        result = generate_weekly_project_reports()
        self.assertGreaterEqual(result["reports_generated"], 1)
        report = ProjectReport.objects.get(project=self.project)
        self.assertEqual(report.metrics["total_tasks"], 1)
        self.assertEqual(report.metrics["completion_rate"], 100.0)


class RealtimeTests(TransactionTestCase):
    def setUp(self):
        self.owner = create_user("wsowner")
        self.organization = create_organization("Realtime Co", self.owner)
        self.workspace = create_workspace(self.organization, self.owner)
        self.project = create_project(self.organization, self.workspace, self.owner)
        self.task = create_task(self.project, title="Live task")
        self.client = Client()
        self.client.force_login(self.owner)

    def cookie_header(self):
        session_id = self.client.cookies["sessionid"].value
        return [(b"cookie", f"sessionid={session_id}".encode())]

    def test_anonymous_socket_is_rejected(self):
        async def run():
            communicator = WebsocketCommunicator(application, "/ws/notifications/")
            connected, code = await communicator.connect()
            return connected, code

        connected, code = async_to_sync(run)()
        self.assertFalse(connected)
        self.assertEqual(code, 4401)

    def test_authenticated_socket_receives_board_update_after_move(self):
        async def run(self):
            communicator = WebsocketCommunicator(
                application,
                f"/ws/projects/{self.project.id}/board/",
                headers=self.cookie_header(),
            )
            connected, _ = await communicator.connect()
            if not connected:
                return connected, None
            ready = await communicator.receive_json_from()
            task = await sync_to_async(Task.objects.get)(pk=self.task.pk)
            await sync_to_async(move_task)(task, Task.STATUS_IN_PROGRESS, 1, self.owner)
            event = await communicator.receive_json_from(timeout=5)
            await communicator.disconnect()
            return connected, (ready, event)

        connected, messages = async_to_sync(run)(self)
        self.assertTrue(connected)
        self.assertEqual(messages[0]["type"], "connection.ready")
        self.assertEqual(messages[1]["type"], "board.update")
        self.assertEqual(messages[1]["payload"]["board"]["in_progress"][0]["title"], "Live task")

    def test_board_presence_updates_are_broadcast(self):
        async def run(self):
            communicator = WebsocketCommunicator(
                application,
                f"/ws/projects/{self.project.id}/board/",
                headers=self.cookie_header(),
            )
            connected, _ = await communicator.connect()
            if not connected:
                return connected, None
            await communicator.receive_json_from()
            await communicator.send_json_to({"action": "presence", "status": "reviewing", "task_id": self.task.id})
            event = await communicator.receive_json_from(timeout=5)
            await communicator.disconnect()
            return connected, event

        connected, event = async_to_sync(run)(self)
        self.assertTrue(connected)
        self.assertEqual(event["type"], "presence.update")
        self.assertEqual(event["payload"]["status"], "reviewing")
        self.assertEqual(event["payload"]["task_id"], self.task.id)

    def test_presence_updates_are_rate_limited(self):
        consumer = BoardConsumer()
        consumer.scope = {"user": self.owner}
        consumer.project_id = self.project.id
        consumer.stream_group = board_group(self.project.id)
        consumer.last_presence = {}

        async def run():
            with patch("pilot.consumers.broadcast_async", new_callable=AsyncMock) as broadcast:
                message = {"action": "presence", "status": "viewing", "task_id": self.task.id}
                await consumer.receive_json(message)
                await consumer.receive_json(message)
                self.assertEqual(broadcast.await_count, 1)

        async_to_sync(run)()
