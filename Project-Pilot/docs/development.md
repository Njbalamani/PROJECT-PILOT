# Development

## Local workflow

1. Create a Python 3.12 virtual environment.
2. Install dependencies with `python -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and adjust local values.
4. Run `python manage.py migrate`.
5. Create an account with `python manage.py createsuperuser`.
6. Start the app with `python manage.py runserver`.

The first authenticated user should create an organization at `/organizations/new/`. Projects, tasks, and dashboard data are created through the UI or API; the project does not ship with seeded activity.

## Quality gate

Run the same local checks used before a release:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

For production-like validation, including deployment checks:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check.ps1 -Production
```

The gate runs Django checks, Ruff lint and format checks, byte compilation, migration drift detection, the full test suite with coverage, OpenAPI validation, static collection, and deployment checks when requested.

## Common commands

```powershell
python manage.py test pilot -v 2
python manage.py makemigrations pilot
python manage.py spectacular --file schema.yml --validate --fail-on-warn
python manage.py collectstatic --noinput
python manage.py check --deploy
```

## Project layout

- `projectpilot/`: ASGI, WSGI, settings, and root URLs.
- `pilot/api_urls.py`: REST API route registry.
- `pilot/views.py`: server-rendered web views.
- `pilot/services.py`: business logic shared by views, APIs, signals, and tasks.
- `pilot/permissions.py`: organization-scoped role checks.
- `pilot/consumers.py`: authenticated WebSocket streams.
- `pilot/templates/`: premium UI templates.
- `pilot/static/pilot/`: application CSS/JS and vendored frontend libraries.
- `pilot/tests/`: regression suite and factories.
- `docs/`: installation, API, architecture, operations, and troubleshooting guides.

## CI

GitHub Actions runs migrations, checks, tests, schema validation, production static collection, and deployment checks against PostgreSQL and Redis services. See `.github/workflows/ci.yml`.

Dependencies are reviewed by Dependabot weekly through `.github/dependabot.yml`.
