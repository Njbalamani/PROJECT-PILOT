# Troubleshooting

## `SECRET_KEY must be set when DEBUG is disabled`

Production and deployment checks require an explicit `SECRET_KEY`. Copy `.env.example` to `.env` and set a long random value before running with `DEBUG=False`.

## Static files fail with a missing manifest

With `DEBUG=False`, Django uses manifest static storage. Run:

```powershell
python manage.py collectstatic --noinput
```

After changing vendored frontend assets, rerun `collectstatic`. Source map references must point to files that exist in `pilot/static/pilot/vendor/`.

## Redirected to organization creation

Authenticated web users need at least one active organization membership. If you are redirected to `/organizations/new/`, create an organization or switch to one you belong to. API and admin paths are not redirected by this rule.

## API returns 403 after switching organizations

The active organization is stored in the session and must match an active membership. Call `POST /api/switch-organization/` with an `organization_id` you belong to, then retry.

## WebSocket closes with 4401 or 4403

- `4401`: the request is anonymous; sign in before opening the socket.
- `4403`: the user is not an active member of the organization or project.

## Timer start returns 400

Only one running timer is allowed per user. Stop the current timer before starting another one.

## Attachment upload is rejected

Only extensions listed in `ALLOWED_ATTACHMENT_EXTENSIONS` are accepted, and files must be 5 MB or smaller. The stored content type is derived from the filename, not from the browser-provided value.

## Duplicate organization or report errors

Organization names are unique, project codes are unique within an organization, and a project can have only one persisted report per period. Rename the organization or reuse the existing report instead of creating a duplicate.

## Health check fails

`GET /health/` returns HTTP 503 when the database is unavailable. Verify database credentials, `DATABASE_URL`, and that the database service is running. In Docker Compose, inspect `docker compose ps` and service logs.

## Redis or Celery jobs do not run

Confirm `REDIS_URL` is reachable from both the web and worker containers. The Celery worker must be running for overdue scans and weekly reports; scheduled beat entries are defined in `projectpilot/settings.py`.

## Request tracing

Every response includes `X-Request-ID`. Send your own `X-Request-ID` header to correlate client and server logs.
