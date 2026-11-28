# API examples

All examples assume a locally running server at `http://127.0.0.1:8000`. The REST API uses Django session authentication, so sign in through `/login/` first and send the session cookie with each request.

For state-changing requests, include the CSRF token from the `csrftoken` cookie in `X-CSRFToken`.

## List organizations

```powershell
curl.exe -b cookies.txt http://127.0.0.1:8000/api/organizations/
```

## Switch the active organization

```powershell
curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" `
  -d '{"organization_id": 1}' `
  http://127.0.0.1:8000/api/switch-organization/
```

## Create a workspace

```powershell
curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" `
  -d '{"name": "Platform", "description": "Core delivery"}' `
  http://127.0.0.1:8000/api/workspaces/
```

## Create a project

```powershell
curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" `
  -d '{"workspace": 1, "name": "Apollo", "code": "APO-1", "status": "active", "priority": "medium", "manager": 1, "member_ids": [2], "color": "#d4af37"}' `
  http://127.0.0.1:8000/api/projects/
```

## Create a task

```powershell
curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" `
  -d '{"project": 1, "title": "Design schema", "priority": "high", "assignee": 2, "estimate_hours": "8.00"}' `
  http://127.0.0.1:8000/api/tasks/
```

## Read a live Kanban snapshot

```powershell
curl.exe -b cookies.txt http://127.0.0.1:8000/api/board/projects/1/
```

## Read a timesheet

```powershell
curl.exe -b cookies.txt "http://127.0.0.1:8000/api/timesheet/?from=2026-11-01&to=2026-11-28"
```

## Start and stop a timer

```powershell
curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" `
  -d '{"description": "Implementation"}' `
  http://127.0.0.1:8000/api/tasks/1/timer/start/

curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" -d '{}' `
  http://127.0.0.1:8000/api/tasks/1/timer/stop/
```

## Add a comment

```powershell
curl.exe -b cookies.txt -H "X-CSRFToken: $csrf" -H "Content-Type: application/json" `
  -d '{"body": "Ready for review @teammate"}' `
  http://127.0.0.1:8000/api/tasks/1/comments/
```

## Read assistant insights

```powershell
curl.exe -b cookies.txt http://127.0.0.1:8000/api/assistant/projects/1/insights/
```

## Interactive documentation

- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- OpenAPI schema: `http://127.0.0.1:8000/api/schema/`
