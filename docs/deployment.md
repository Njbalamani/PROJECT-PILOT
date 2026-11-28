# Deployment checklist

## Environment

- Set `DEBUG=False`.
- Set a long random `SECRET_KEY`; never reuse the development key.
- Set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` to the real hostnames.
- Keep `SECURE_SSL_REDIRECT=True` behind HTTPS.
- Configure `DATABASE_URL` for PostgreSQL and `REDIS_URL` for Channels and Celery.
- Confirm proxy headers send `X-Forwarded-Proto: https` when TLS terminates upstream.

## Build

```powershell
python -m pip install -r requirements.txt
python manage.py check --deploy
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py spectacular --validate --fail-on-warn
```

## Runtime

- Run the web service with Daphne so HTTP and WebSockets share the ASGI application.
- Run a Celery worker for overdue scans and a Celery beat process for weekly reports.
- Serve static files through WhiteNoise from `staticfiles/`.
- Keep `media/` on persistent storage; uploaded attachments are not static assets.
- Monitor `GET /health/` for database availability.

## Verification

```powershell
curl.exe -i https://your-host.example/health/
curl.exe -i -H "X-Request-ID: smoke-1" https://your-host.example/
```

Responses should include `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, and `Cross-Origin-Opener-Policy: same-origin`.

## Operations

- Back up PostgreSQL and the persistent `media/` directory together.
- Rotate `SECRET_KEY` deliberately; sessions and tokens will be invalidated.
- Review `/api/docs/` after each API change.
- Roll back by deploying the previous image and running the reverse migration only when required.
- Never expose `.env`, source control metadata, or test artifacts in the public web root.
