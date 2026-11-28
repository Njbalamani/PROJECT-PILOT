"""WebSocket URL routing."""

from django.urls import path

from pilot.consumers import BoardConsumer, NotificationConsumer, OrganizationConsumer

websocket_urlpatterns = [
    path("ws/notifications/", NotificationConsumer.as_asgi()),
    path("ws/organizations/<int:organization_id>/", OrganizationConsumer.as_asgi()),
    path("ws/projects/<int:project_id>/board/", BoardConsumer.as_asgi()),
]
