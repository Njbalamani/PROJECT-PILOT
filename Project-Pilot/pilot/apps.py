"""ProjectPilot application configuration."""

from django.apps import AppConfig


class PilotConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pilot"
    verbose_name = "ProjectPilot"

    def ready(self):
        from django.contrib import admin

        admin.site.site_header = "ProjectPilot Administration"
        admin.site.site_title = "ProjectPilot Admin"
        admin.site.index_title = "Workspace management"

        from . import signals  # noqa: F401
