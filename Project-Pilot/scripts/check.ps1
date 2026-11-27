param(
    [switch]$Production
)

$ErrorActionPreference = "Stop"

function Assert-LastExitCode {
    param(
        [string]$Step
    )

    if ($LASTEXITCODE -ne 0) {
        throw "Quality gate failed at: $Step"
    }
}

$env:DEBUG = if ($Production) { "False" } else { "True" }
$env:SECRET_KEY = if ($env:SECRET_KEY) { $env:SECRET_KEY } else { "quality-gate-secret-key-abcdefghijklmnopqrstuvwxyz0123456789" }
$env:ALLOWED_HOSTS = if ($env:ALLOWED_HOSTS) { $env:ALLOWED_HOSTS } else { "localhost,127.0.0.1,testserver" }
$env:CSRF_TRUSTED_ORIGINS = if ($env:CSRF_TRUSTED_ORIGINS) { $env:CSRF_TRUSTED_ORIGINS } else { "http://localhost,http://127.0.0.1" }
$env:SECURE_SSL_REDIRECT = "False"

python manage.py check
Assert-LastExitCode "Django checks"

python -m ruff check .
Assert-LastExitCode "Ruff lint"

python -m ruff format --check .
Assert-LastExitCode "Ruff format"

python -m compileall -q projectpilot pilot
Assert-LastExitCode "Byte compilation"

python manage.py makemigrations --check --dry-run
Assert-LastExitCode "Migration drift"

python -m coverage run manage.py test pilot -v 1
Assert-LastExitCode "Test suite"

python -m coverage report
Assert-LastExitCode "Coverage threshold"

python manage.py spectacular --validate --fail-on-warn | Out-Null
Assert-LastExitCode "OpenAPI validation"

python manage.py collectstatic --noinput
Assert-LastExitCode "Static collection"

if ($Production) {
    $env:SECURE_SSL_REDIRECT = "True"
    python manage.py check --deploy
    Assert-LastExitCode "Deployment checks"
}

"ProjectPilot quality gate passed"
