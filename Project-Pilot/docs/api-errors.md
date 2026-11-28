# API error contracts

ProjectPilot uses standard DRF error responses. Clients should branch on HTTP status first, then inspect the JSON body.

## Status codes

| Status | Meaning | Typical causes |
|---|---|---|
| `400 Bad Request` | Validation or business-rule rejection | Missing/invalid fields, dates out of order, duplicate members, cross-organization references |
| `401 Unauthorized` | Authentication required | Missing or expired session for an endpoint that only requires authentication |
| `403 Forbidden` | Authenticated but not permitted | Wrong organization, insufficient role, attempted cross-organization access |
| `404 Not Found` | Object unavailable in the current scope | Object does not exist, belongs to another organization, or is filtered out by ownership scoping |
| `405 Method Not Allowed` | Unsupported HTTP method | Calling a read-only action with a write method |
| `429 Too Many Requests` | Throttled | Too many requests from one user or IP |

## Response shapes

Field-level validation errors are keyed by field name:

```json
{
  "end_date": ["End date must be on or after the start date."]
}
```

Non-field validation errors use `non_field_errors`:

```json
{
  "non_field_errors": ["Project users must be members of the active organization."]
}
```

Permission and permission-like errors use `detail`:

```json
{
  "detail": "You do not belong to that organization."
}
```

`ValidationError` raised without a field key also uses `detail`, for example invalid timesheet dates or timer requests.

## Authorization rules

- Organization membership is required for all organization-scoped endpoints.
- Creating organizations requires authentication only.
- Creating or changing organization members requires an owner or admin role.
- Creating workspaces, teams, projects, milestones, and project members requires an owner, admin, or manager role.
- Project-level writes require organization-level management rights or project manager membership.
- Task creation requires project membership; task editing allows managers, contributors, the assignee, and the reporter.
- Task deletion requires project management rights.
- Comments may be deleted by their author or an organization owner/admin.
- Time entries are visible only to their owner unless the user has organization management rights.

## Cross-organization access

Cross-organization identifiers are treated as forbidden rather than leaked as missing objects where the active organization can be established:

- Querying another organization with `?organization=<id>` returns `403`.
- Analytics, assistant, and board endpoints with a foreign project return `403`.
- Nested resource lookups that cannot resolve inside the active organization return `403`.

Ownership-scoped resources can return `404` when the object exists elsewhere but is filtered out of the caller’s queryset, which avoids exposing whether it exists.

## Client guidance

- Send `Accept: application/json` so DRF does not render browsable HTML.
- For session-authenticated writes, send the CSRF token in `X-CSRFToken`.
- Treat `403` as a permissions/context problem and `404` as an object-scope problem; do not retry with a different organization identifier unless the user intentionally switches organizations.
- Surface the first error message from a field error beside the corresponding form control.
