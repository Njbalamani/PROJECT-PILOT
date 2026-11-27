"""Template context shared across the enterprise UI."""


def projectpilot_context(request):
    context = {"app_name": "ProjectPilot"}
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return context

    context["organizations"] = getattr(request, "organizations", [])
    context["active_organization"] = getattr(request, "organization", None)
    context["active_role"] = getattr(request, "organization_role", None)
    context["unread_notifications"] = user.notifications.filter(read_at__isnull=True).count()
    return context
