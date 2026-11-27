# PROJECT-PILOT

[![CI](https://github.com/Njbalamani/PROJECT-PILOT/actions/workflows/ci.yml/badge.svg)](https://github.com/Njbalamani/PROJECT-PILOT/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Enterprise project management and team collaboration platform built with Django, Django REST Framework, PostgreSQL, Celery, Redis and Django Channels.

## Repository layout

```text
PROJECT-PILOT/
├── .github/              # Repository-level CI and contribution templates
├── Project-Pilot/        # Complete deployable Django application
│   ├── docs/             # Installation, API, security, deployment and testing guides
│   ├── pilot/            # Django app: models, APIs, views, WebSockets, tests, assets
│   ├── projectpilot/     # Django project settings, ASGI, Celery and routing
│   ├── scripts/          # Local quality gate
│   ├── README.md         # Full project documentation and diagrams
│   └── requirements.txt  # Runtime dependencies
├── LICENSE
└── README.md
```

## Open the project

Start with the full project README: [Project-Pilot/README.md](Project-Pilot/README.md).

It includes:

- System architecture, request-flow, data-model and CI flow diagrams.
- Windows and macOS/Linux installation commands.
- Docker deployment instructions.
- Environment configuration reference.
- Test and quality-gate commands.
- API, security, deployment and troubleshooting documentation links.

## Quick clone

```powershell
git clone https://github.com/Njbalamani/PROJECT-PILOT.git PROJECT-PILOT
cd PROJECT-PILOT\Project-Pilot
```

```bash
git clone https://github.com/Njbalamani/PROJECT-PILOT.git PROJECT-PILOT
cd PROJECT-PILOT/Project-Pilot
```

## License

MIT © 2026 N J Bala Manikantan. See [LICENSE](LICENSE).
