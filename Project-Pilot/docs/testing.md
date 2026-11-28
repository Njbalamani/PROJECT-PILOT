# Testing

Run the full suite:

```powershell
python manage.py test pilot -v 2
```

## Coverage areas

| Area | Test module |
| --- | --- |
| Organization creation, signup, switching, isolation | `pilot/tests/test_organizations.py` |
| Project creation, task assignment, Kanban moves, comments, mentions, attachments, timers, permissions, analytics | `pilot/tests/test_projects_tasks.py` |
| AI predictions, scheduled jobs, authenticated WebSockets and board broadcasts | `pilot/tests/test_realtime.py` |
| Every major UI page renders with live database records | `pilot/tests/test_web.py` |

The tests use Django's test database and never depend on seeded or fake activity. Password hashing uses a fast hasher only while `test` is in `sys.argv`; deployed configurations keep Django's secure default hashers. Test runs also bypass manifest static storage so the suite works in production-like environments without running `collectstatic` first.

## Additional checks

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py collectstatic --noinput
python manage.py spectacular --validate --fail-on-warn
python manage.py check --deploy
ruff check .
ruff format --check .
coverage run manage.py test pilot -v 2
coverage report
```

Coverage fails below 65% total. Development dependencies are pinned in `requirements-dev.txt`.

GitHub Actions runs these checks with PostgreSQL and Redis services; see `.github/workflows/ci.yml`.
