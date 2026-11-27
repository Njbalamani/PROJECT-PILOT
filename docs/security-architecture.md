# Security architecture

## Authentication

Web views use Django's session authentication and CSRF protection. REST endpoints use DRF session authentication, and WebSocket consumers reject anonymous connections with close code `4401`.

## Organization isolation

The active organization is stored in the session and resolved on every request. Views and API querysets are scoped to the active organization and the user's active memberships. Users without an organization are redirected to organization creation for web pages, while API and admin routes return authorization errors instead of redirecting.

## Authorization

Organization roles are owner, admin, manager, member, and viewer. Project roles are manager, contributor, and viewer. Permission classes validate role and organization membership before mutations, including task creation, milestone writes, timer actions, audit log access, and role changes. Owner role changes are blocked.

## WebSockets

Notification, organization, and board streams authenticate from the session. Organization and board consumers additionally verify active membership and, for board streams, project membership. Presence updates are validated and rate limited. Unauthorized sockets close with `4403`.

## Uploads

Attachments are served through an authenticated download endpoint rather than exposing `media/` statically. Extensions are allow-listed, size is limited, paths are namespaced by organization and task, and stored content types are derived server-side from the filename.

## Secrets and configuration

Secrets come from environment variables and `.env` files that are excluded from version control. Production mode requires an explicit `SECRET_KEY`, secure cookies, SSL redirect, HSTS, and proxy SSL header support. `SECURE_SSL_REDIRECT` can be disabled temporarily behind a trusted TLS-terminating proxy during local verification.

## Response hardening

Every response includes `X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Cross-Origin-Opener-Policy`. The health endpoint does not expose database credentials or connection details.

## Auditability

Task activity, notifications, and audit logs record security-relevant changes with actor and organization context. Audit log reads are restricted to privileged organization roles. Sensitive query parameters and secrets are not logged.

## Operations

Use `docs/deployment.md` for the production checklist. Report suspected vulnerabilities privately according to `SECURITY.md`.
