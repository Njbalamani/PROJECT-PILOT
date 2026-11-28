# Changelog

All notable changes to ProjectPilot are documented in this file.

## [Unreleased]

### Added

- Organization-isolated projects, workspaces, tasks, milestones, comments, attachments, and activity history.
- React Kanban board with live task updates and presence broadcasts over WebSockets.
- Time tracking, timesheets, analytics, weekly reports, audit logs, and notifications.
- Deterministic AI assistant insights with explicit evidence and prediction labeling.
- REST API with interactive documentation and OpenAPI schema validation.
- GitHub Actions CI, Docker Compose deployment, health checks, and production static asset validation.
- Request tracing, security headers, database indexes, and report uniqueness constraints.
- Web-flow, permission, serializer-validation, and API error-contract regression coverage.
- Professional README with architecture, request-flow, data-model, and CI flow diagrams plus explicit installation commands.
- Deployable application layout under `Project-Pilot/` with a repository-level README index and CI configuration.

### Fixed

- Project API updates now write audit logs with the project organization instead of the project instance.

### Security

- Server-derived attachment content types, safe redirect handling, organization-scoped authorization checks, and inactive-organization WebSocket rejection.
