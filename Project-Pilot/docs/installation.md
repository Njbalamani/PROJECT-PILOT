# Installation

## Windows development setup

1. Open PowerShell in the project directory:
   `C:\Users\bmani\OneDrive\Desktop\Project-Pilot\Project-Pilot`
2. Create and activate a virtual environment:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Copy the environment template:
   ```powershell
   copy .env.example .env
   ```
   Keep `DB_ENGINE=django.db.backends.sqlite3` for a zero-configuration local database.
5. Apply migrations and create an administrator:
   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   ```
6. Start the ASGI server so HTTP and WebSockets share one process:
   ```powershell
   daphne -b 127.0.0.1 -p 8000 projectpilot.asgi:application
   ```
   `python manage.py runserver` also works for development.

## PostgreSQL

Set `DATABASE_URL` in `.env` (replace `change-me` with a strong password):

```env
DATABASE_URL=postgresql://projectpilot:change-me@localhost:5432/projectpilot
```

Create the database first:

```sql
CREATE USER projectpilot WITH PASSWORD 'change-me';
CREATE DATABASE projectpilot OWNER projectpilot;
```

Then run `python manage.py migrate`.

Alternatively use discrete values:

```env
DB_ENGINE=django.db.backends.postgresql
DB_NAME=projectpilot
DB_USER=projectpilot
DB_PASSWORD=change-me
DB_HOST=localhost
DB_PORT=5432
```

## Redis and Celery

For production-like real-time channels and background jobs, run Redis and set:

```env
REDIS_URL=redis://localhost:6379/1
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

Start the worker and scheduler:

```powershell
celery -A projectpilot worker -l info
celery -A projectpilot beat -l info
```

For tests or a single-process demo, set `CELERY_TASK_ALWAYS_EAGER=True`.

## Docker deployment

```powershell
copy .env.example .env
docker compose up --build
```

The compose file overrides database and Redis hosts for container networking. The web service runs Daphne on port 8000. For HTTPS, place a reverse proxy in front of the ASGI service and set:

```env
DEBUG=False
SECURE_SSL_REDIRECT=True
ALLOWED_HOSTS=your-domain.example
CSRF_TRUSTED_ORIGINS=https://your-domain.example
```

## Static assets

React, GSAP, Chart.js and Three.js are vendored under `pilot/static/pilot/vendor/`, so the interface does not depend on external CDNs. Run `python manage.py collectstatic --noinput` before serving static files in production.

## First-use checklist

1. Register or sign in.
2. Create a workspace under your organization.
3. Create a project with objectives, manager, dates and members.
4. Add milestones and tasks.
5. Open the Kanban board and drag a task between columns.
6. Add comments with `@username` mentions and attachments.
7. Start a timer, stop it, then review time tracking and analytics.
8. Open the assistant to see evidence-based predictions.
