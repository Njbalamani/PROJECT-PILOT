# API reference

Interactive Swagger UI is available at `/api/docs/`; the machine-readable schema is at `/api/schema/`.

All endpoints require authentication. Organization-scoped viewsets resolve the active organization from the session, or from the `organization` query parameter when the user belongs to that organization. Switch the session organization with `POST /api/switch-organization/`. Analytics, timesheet, notification, activity, report and audit endpoints use the session organization only.

## Resource endpoints

| Resource | Base path |
| --- | --- |
| Organizations | `/api/organizations/` |
| Organization members | `/api/organization-members/` |
| Workspaces | `/api/workspaces/` |
| Teams | `/api/teams/` |
| Projects | `/api/projects/` |
| Project members | `/api/projects/<project_id>/members/` |
| Milestones | `/api/milestones/` |
| Tasks | `/api/tasks/` |
| Comments | `/api/tasks/<task_id>/comments/` |
| Attachments | `/api/tasks/<task_id>/attachments/` |
| Time entries | `/api/time-entries/` |
| Notifications | `/api/notifications/` |
| Activity | `/api/activities/` |
| Reports | `/api/reports/` |
| Audit logs | `/api/audit-logs/` (administrators only) |

## Actions and analytics

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/tasks/<id>/move/` | Validate and persist a Kanban move: `{status, position}` |
| `POST` | `/api/tasks/<id>/timer/start/` | Start a task timer |
| `POST` | `/api/tasks/<id>/timer/stop/` | Stop the active timer for that task |
| `POST` | `/api/notifications/<id>/read/` | Mark one notification read |
| `POST` | `/api/notifications/read-all/` | Mark all notifications read |
| `GET` | `/api/analytics/overview/` | Live portfolio metrics; optional `?project=<id>` |
| `GET` | `/api/assistant/projects/<id>/insights/` | Predictive assistant output |
| `GET` | `/api/board/projects/<id>/` | Board snapshot used by the React Kanban |
| `GET` | `/api/timesheet/?from=YYYY-MM-DD&to=YYYY-MM-DD` | Recorded time rows and totals |

## WebSockets

| Path | Authorization | Events |
| --- | --- | --- |
| `/ws/notifications/` | Authenticated user | `notification.new` |
| `/ws/organizations/<id>/` | Organization member | `activity.update` |
| `/ws/projects/<id>/board/` | Member of the project organization | `board.update`, `presence.update` |

Each socket accepts `{action: "ping"}` and responds with `pong`.

## Example Kanban move

```http
POST /api/tasks/42/move/
Content-Type: application/json
X-CSRFToken: <token>

{"status": "in_progress", "position": 1}
```

The API writes the change, records an activity entry, notifies the assignee and broadcasts the new board to connected clients.
