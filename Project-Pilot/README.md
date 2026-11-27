# ProjectPilot

[![CI](https://github.com/Njbalamani/PROJECT-PILOT/actions/workflows/ci.yml/badge.svg)](https://github.com/Njbalamani/PROJECT-PILOT/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](https://www.python.org/)

Enterprise project management and team collaboration platform built with Django, Django REST Framework, PostgreSQL, Celery, Redis and Django Channels.

ProjectPilot gives each organization an isolated workspace with projects, milestones, tasks, live Kanban boards, collaboration feeds, time tracking, analytics, audit history and a deterministic evidence-based assistant.

## Table of contents

- [Highlights](#highlights)
- [System architecture](#system-architecture)
- [Request flow](#request-flow)
- [Data model](#data-model)
- [CI and delivery flow](#ci-and-delivery-flow)
- [Requirements](#requirements)
- [Installation](#installation)
- [Docker deployment](#docker-deployment)
- [Environment configuration](#environment-configuration)
- [Verification](#verification)
- [Key routes](#key-routes)
- [Security model](#security-model)
- [Documentation](#documentation)
- [License](#license)

## Highlights

- Organization workspaces, teams, memberships and role-based access control.
- Projects, objectives, milestones, tasks, comments, attachments and activity history.
- React-powered live Kanban with drag-and-drop and authenticated WebSocket updates.
- Team mentions, notifications, collaboration feeds and scheduled reports.
- Start/stop timers, manual entries, timesheets and effort analytics.
- Evidence-based AI project assistant with clearly labelled predictions.
- Premium midnight/navy glassmorphism UI using GSAP, Chart.js and Three.js.
- Organization-level data isolation on every page, API, socket and background job.
- OpenAPI schema, interactive API documentation and documented error contracts.
- No seeded fake projects, fake activity or hardcoded statistics.

## System architecture

```mermaid
flowchart LR
    Browser[Browser / Client] -->|HTTPS + session| Daphne[Daphne ASGI Server]
    Daphne --> Middleware[Request ID + Organization Middleware]
    Middleware --> Django[Django Views]
    Middleware --> API[DRF REST API]
    Django --> Services[Domain Services]
    API --> Services
    Services --> ORM[Django ORM]
    Services --> Cache[(Redis)]
    Services --> Tasks[Celery Worker]
    Tasks --> Beat[Celery Beat]
    ORM --> DB[(PostgreSQL)]
    Daphne <-->|Channels WebSockets| Cache
    Services --> Files[(Static and Media Storage)]
    Tasks --> Notifications[Notifications and Reports]
```

## Request flow

```mermaid
sequenceDiagram
    participant Client as Browser
    participant Middleware as Middleware
    participant View as View / API
    participant Permission as Permissions
    participant DB as Database
    participant Socket as WebSocket

    Client->>Middleware: HTTP request with session
    Middleware->>DB: Validate active organization membership
    Middleware->>View: Attach request.organization and request ID
    View->>Permission: Check organization, role and object access
    Permission->>DB: Read scoped membership or project role
    View->>DB: Read or write organization-scoped records
    View-->>Socket: Broadcast task and notification events
    Socket-->>Client: Live board and notification update
    View-->>Client: Rendered page or JSON response
```

## Data model

```mermaid
erDiagram
    USER ||--o{ ORGANIZATION_MEMBER : joins
    ORGANIZATION ||--o{ ORGANIZATION_MEMBER : has
    ORGANIZATION ||--o{ WORKSPACE : contains
    WORKSPACE ||--o{ PROJECT : hosts
    ORGANIZATION ||--o{ PROJECT : scopes
    PROJECT ||--o{ PROJECT_MEMBER : has
    USER ||--o{ PROJECT_MEMBER : joins
    PROJECT ||--o{ MILESTONE : tracks
    PROJECT ||--o{ TASK : contains
    TASK ||--o{ TASK_COMMENT : has
    TASK ||--o{ TASK_ATTACHMENT : has
    TASK ||--o{ TIME_ENTRY : records
    TASK ||--o{ TASK_ACTIVITY : logs
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ AUDIT_LOG : performs
```

## CI and delivery flow

```mermaid
flowchart LR
    Push[Push or Pull Request] --> CI[GitHub Actions]
    CI --> Deps[Install Python and Node Dependencies]
    Deps --> Check[Django System Checks]
    Check --> Test[Tests and Coverage]
    Test --> Schema[OpenAPI Schema Validation]
    Schema --> Static[Production Static Collection]
    Static --> Deploy[Deploy Check]
    Deploy --> Ready[Main Branch Ready]
```

## Requirements

| Requirement | Version | Notes |
| --- | --- | --- |
| Python | 3.12+ | Required for the Django 6 application |
| pip | Latest | Used for Python dependencies |
| PostgreSQL | 16+ | Optional locally; enabled through Docker Compose or `DATABASE_URL` |
| Redis | 7+ | WebSockets, Celery broker and cache |
| Node.js | 20+ | Optional; frontend dependencies are vendored in the repository |
| Docker Desktop | Latest | Optional; provides the full production-like stack |

## Installation

### Windows PowerShell

```powershell
git clone https://github.com/Njbalamani/PROJECT-PILOT.git PROJECT-PILOT
cd PROJECT-PILOT\Project-Pilot
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### macOS or Linux

```bash
git clone https://github.com/Njbalamani/PROJECT-PILOT.git PROJECT-PILOT
cd PROJECT-PILOT/Project-Pilot
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Registering through the UI creates your first organization and makes you its owner. The default local database is SQLite, so the application starts immediately without PostgreSQL.

Install frontend packages only when rebuilding or updating vendored assets:

```powershell
npm install
```

## Docker deployment

The Docker Compose stack provides PostgreSQL, Redis, Daphne, a Celery worker and Celery beat. Migrations run automatically before the web service starts.

```powershell
copy .env.example .env
docker compose up --build
docker compose exec web python manage.py createsuperuser
```

For production, set `DEBUG=False`, a strong `SECRET_KEY`, a unique `POSTGRES_PASSWORD`, and your real `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` before starting. See [docs/deployment.md](docs/deployment.md).

## Environment configuration

| Variable | Development | Production |
| --- | --- | --- |
| `SECRET_KEY` | Local development value | Long random secret |
| `DEBUG` | `True` | `False` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Public hostnames only |
| `CSRF_TRUSTED_ORIGINS` | `http://localhost:8000` | HTTPS origins only |
| `DB_ENGINE` / `DATABASE_URL` | SQLite by default | PostgreSQL connection URL |
| `REDIS_URL` | Local Redis | Managed Redis URL |
| `CELERY_BROKER_URL` | Redis DB 0 | Managed broker URL |
| `CELERY_RESULT_BACKEND` | Redis DB 0 | Managed result backend URL |
| `POSTGRES_DB` | `projectpilot` | Production database name |
| `POSTGRES_USER` | `projectpilot` | Production role |
| `POSTGRES_PASSWORD` | `change-me` | Strong unique password |
| `TIME_ZONE` | `UTC` | Preferred project timezone |

## Verification

Run the full test suite:

```powershell
python manage.py test pilot -v 2
```

Run the complete local quality gate:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

Run the production-like gate, including deployment checks:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check.ps1 -Production
```

Run lint and formatting directly:

```powershell
python -m ruff check .
python -m ruff format --check .
```

## Key routes

| Area | URL |
| --- | --- |
| Organization dashboard | `/dashboard/` |
| Projects | `/projects/` |
| Project dashboard | `/projects/<id>/` |
| Live Kanban | `/projects/<id>/board/` |
| Collaboration | `/projects/<id>/collaboration/` |
| AI assistant | `/projects/<id>/assistant/` |
| Time tracking | `/time/` |
| Analytics | `/analytics/` |
| Notifications | `/notifications/` |
| Health check | `/health/` |
| API documentation | `/api/docs/` |
| OpenAPI schema | `/api/schema/` |

## Security model

- Django session authentication plus DRF token authentication for APIs.
- Active-organization middleware resolves a validated membership for every request.
- QuerySets are filtered by organization before object-level role checks.
- Organization owners and admins manage members and workspace structure.
- Project managers manage projects; contributors can edit assigned work.
- WebSocket consumers reject anonymous and non-member connections.
- Uploads are limited by size and extension and stored outside the repository.
- Activity and audit records capture meaningful state changes.
- Production settings enable HTTPS cookies, HSTS, referrer policy and frame denial.

## AI prediction disclaimer

All assistant output is derived from stored project evidence and is explicitly labelled as a **Prediction**. Capacity assumptions are estimates and do not guarantee delivery outcomes. No external AI service or API key is required.

## Documentation

- [Installation](docs/installation.md)
- [Development](docs/development.md)
- [Security architecture](docs/security-architecture.md)
- [API reference](docs/api.md)
- [API examples](docs/api-examples.md)
- [API error contracts](docs/api-errors.md)
- [Architecture](docs/architecture.md)
- [Database ER diagram](docs/database-er-diagram.md)
- [Testing](docs/testing.md)
- [Deployment checklist](docs/deployment.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [Code of conduct](CODE_OF_CONDUCT.md)

## License

MIT © 2026 N J Bala Manikantan. See [LICENSE](LICENSE).
