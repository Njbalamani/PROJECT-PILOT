# Contributing

Thanks for improving ProjectPilot.

## Development setup

1. Create and activate a Python 3.12 virtual environment.
2. Run `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and adjust values for your machine.
4. Run `python manage.py migrate`.
5. Run `python manage.py createsuperuser`.
6. Run `python manage.py runserver`.

## Before opening a pull request

- Keep changes focused on one issue or feature.
- Add or update tests for behavior changes.
- Run `python manage.py test pilot`.
- Run `python manage.py check --deploy` with production-like environment variables.
- Run `python manage.py spectacular --validate --fail-on-warn` when changing the API.
- Run `python manage.py makemigrations --check --dry-run` when changing models.
- Never commit `.env`, database files, uploaded media, secrets, or generated static files.

## Commit style

Use short imperative commit messages, for example `Fix timesheet user filter` or `Add board presence tests`.

## Pull requests

Describe the problem, the fix, and how you verified it. Link related issues and note any migration or deployment steps. Maintainers may ask for changes before merging.
