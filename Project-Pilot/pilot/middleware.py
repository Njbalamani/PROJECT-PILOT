"""Resolves request tracing and the user's active organization for every request."""

from uuid import uuid4

from django.shortcuts import redirect


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = request.headers.get("X-Request-ID", "").strip()[:64] or uuid4().hex
        response = self.get_response(request)
        response.headers["X-Request-ID"] = request.request_id
        return response


NO_ORGANIZATION_PATHS = {
    "/",
    "/health/",
    "/robots.txt",
    "/signup/",
    "/login/",
    "/logout/",
    "/organizations/",
    "/organizations/new/",
    "/organizations/switch/",
}


class OrganizationContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.organization = None
        request.organization_role = None
        request.organizations = []
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            memberships = list(
                user.organization_memberships.select_related("organization")
                .filter(organization__is_active=True)
                .order_by("organization__name")
            )
            request.organizations = [membership.organization for membership in memberships]
            active_id = request.session.get("active_organization_id")
            membership = next((m for m in memberships if m.organization_id == active_id), None)
            if membership is None and memberships:
                membership = memberships[0]
                request.session["active_organization_id"] = membership.organization_id
            if membership is None:
                if not request.path.startswith(("/admin/", "/api/", "/static/", "/media/")):
                    if request.path not in NO_ORGANIZATION_PATHS:
                        return redirect("organization-create")
            else:
                request.organization = membership.organization
                request.organization_role = membership.role
        return self.get_response(request)
