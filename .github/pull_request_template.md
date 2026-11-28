## Summary

<!-- Describe the change and the issue it closes. -->

Closes #

## Verification

- [ ] `python manage.py test pilot`
- [ ] `python manage.py check --deploy` with production-like environment variables
- [ ] `python manage.py spectacular --validate --fail-on-warn` when the API changed
- [ ] `python manage.py makemigrations --check --dry-run` when models changed

## Deployment notes

<!-- Migrations, environment variables, infrastructure changes, or none. -->

## Checklist

- [ ] No secrets, `.env` files, media uploads, or generated static files are included.
- [ ] Behavior changes have tests.
- [ ] Documentation is updated if needed.
