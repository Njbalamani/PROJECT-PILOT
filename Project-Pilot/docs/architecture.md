# Architecture diagram

```mermaid
flowchart TB
    Browser["Browser UI<br/>HTML/CSS/JS · React Kanban · GSAP · Chart.js · Three.js"] -->|HTTPS| Daphne["Daphne ASGI"]
    Browser -->|WSS| Daphne

    Daphne --> Django["Django application"]
    Django --> Middleware["Security · Sessions · CSRF · Organization context"]
    Middleware --> Web["Server-rendered dashboards"]
    Middleware --> API["DRF REST API"]

    Web --> Services["Domain services<br/>analytics · predictions · timers · permissions"]
    API --> Services

    Services --> ORM["Django ORM"]
    ORM --> PG[("PostgreSQL<br/>organization-isolated records")]

    Django --> Channels["Django Channels consumers"]
    Channels --> Redis[("Redis channel layer")]
    Channels --> Browser

    Services --> Celery["Celery tasks<br/>overdue scan · weekly reports"]
    Celery --> Broker[("Redis broker")]
    Celery --> PG

    Services --> Files[("Validated media storage")]
    API --> Files

    subgraph SecurityBoundary["Security boundary"]
        Middleware
        Services
        Channels
    end
```

## Request lifecycle

1. Daphne receives HTTP and WebSocket traffic on the same ASGI application.
2. Middleware resolves the authenticated user and validates their active organization membership.
3. Web views and DRF viewsets apply organization-scoped querysets, then role-based object permissions.
4. Domain services perform writes, create activity/audit records and emit channel events.
5. PostgreSQL stores all business data; Redis distributes real-time events and Celery jobs.

## Deployment topology

- `web`: Daphne ASGI process (HTTP + WebSockets).
- `worker`: Celery task execution.
- `beat`: Celery periodic schedule.
- `db`: PostgreSQL.
- `redis`: channel layer, broker and result backend.
