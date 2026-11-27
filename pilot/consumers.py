"""Authenticated WebSocket consumers for organization, board, and notification streams."""

import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import OrganizationMember, Project
from .services import board_group, broadcast_async, organization_group, user_group


class SecureConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return
        if not await self.authorized(user):
            await self.close(code=4403)
            return
        await self.channel_layer.group_add(self.stream_group, self.channel_name)
        await self.accept()
        await self.send_json({"type": "connection.ready", "group": self.stream_group})

    async def disconnect(self, code):
        if hasattr(self, "stream_group"):
            await self.channel_layer.group_discard(self.stream_group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if content.get("action") == "ping":
            await self.send_json({"type": "pong", "timestamp": content.get("timestamp")})

    async def authorized(self, user):
        raise NotImplementedError

    async def activity_update(self, event):
        await self.send_json({"type": "activity.update", "payload": event["payload"]})

    async def notification_new(self, event):
        await self.send_json({"type": "notification.new", "payload": event["payload"]})

    async def board_update(self, event):
        await self.send_json({"type": "board.update", "payload": event["payload"]})


class NotificationConsumer(SecureConsumer):
    async def authorized(self, user):
        self.stream_group = user_group(user.id)
        return True


class OrganizationConsumer(SecureConsumer):
    async def connect(self):
        self.organization_id = int(self.scope["url_route"]["kwargs"]["organization_id"])
        self.stream_group = organization_group(self.organization_id)
        await super().connect()

    @database_sync_to_async
    def authorized(self, user):
        return OrganizationMember.objects.filter(
            user=user, organization_id=self.organization_id, organization__is_active=True
        ).exists()

    async def receive_json(self, content, **kwargs):
        await super().receive_json(content, **kwargs)


class BoardConsumer(SecureConsumer):
    async def connect(self):
        self.project_id = int(self.scope["url_route"]["kwargs"]["project_id"])
        self.stream_group = board_group(self.project_id)
        self.last_presence: dict[int, float] = {}
        await super().connect()

    @database_sync_to_async
    def authorized(self, user):
        project = Project.objects.select_related("organization").filter(id=self.project_id).first()
        if not project or not project.organization.is_active:
            return False
        return OrganizationMember.objects.filter(user=user, organization=project.organization).exists()

    @database_sync_to_async
    def valid_task_id(self, task_id: int) -> bool:
        return Project.objects.filter(id=self.project_id, tasks__id=task_id).exists()

    async def receive_json(self, content, **kwargs):
        if content.get("action") == "ping":
            await super().receive_json(content, **kwargs)
            return
        if content.get("action") == "presence":
            user = self.scope["user"]
            raw_task_id = content.get("task_id")
            task_id = int(raw_task_id) if str(raw_task_id or "").isdigit() else None
            if task_id and not await self.valid_task_id(task_id):
                task_id = None
            status = str(content.get("status", "viewing")).strip()[:40] or "viewing"
            now = time.monotonic()
            if now - self.last_presence.get(user.id, 0) < 1.0:
                return
            self.last_presence[user.id] = now
            await broadcast_async(
                self.stream_group,
                "presence.update",
                {
                    "user": user.get_full_name() or user.username,
                    "status": status,
                    "task_id": task_id,
                },
            )

    async def presence_update(self, event):
        await self.send_json({"type": "presence.update", "payload": event["payload"]})
