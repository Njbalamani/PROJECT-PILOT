# Database entity-relationship diagram

```mermaid
erDiagram
    USER ||--o{ ORGANIZATION : owns
    USER ||--o{ ORGANIZATION_MEMBER : "has memberships"
    ORGANIZATION ||--o{ ORGANIZATION_MEMBER : contains
    ORGANIZATION ||--o{ WORKSPACE : contains
    ORGANIZATION ||--o{ PROJECT : contains
    ORGANIZATION ||--o{ TASK : scopes
    ORGANIZATION ||--o{ TASK_ACTIVITY : records
    ORGANIZATION ||--o{ NOTIFICATION : sends
    ORGANIZATION ||--o{ AUDIT_LOG : logs

    WORKSPACE ||--o{ TEAM : includes
    WORKSPACE ||--o{ PROJECT : groups
    TEAM ||--o{ USER : "has members"

    PROJECT ||--o{ PROJECT_MEMBER : assigns
    USER ||--o{ PROJECT_MEMBER : "joins via"
    PROJECT ||--o{ MILESTONE : tracks
    PROJECT ||--o{ TASK : contains
    PROJECT ||--o{ PROJECT_REPORT : summarises
    PROJECT ||--o{ TASK_ACTIVITY : contextualises

    TASK ||--o{ TASK_COMMENT : discusses
    TASK ||--o{ TASK_ATTACHMENT : stores
    TASK ||--o{ TASK_ACTIVITY : records
    TASK ||--o{ TIME_ENTRY : tracks
    MILESTONE ||--o{ TASK : groups
    USER ||--o{ TASK : "assigned/reported"
    USER ||--o{ TASK_COMMENT : authors
    USER ||--o{ TASK_ATTACHMENT : uploads
    USER ||--o{ TIME_ENTRY : logs
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ AUDIT_LOG : performs

    USER {
        bigint id PK
        string username UK
        string email UK
        string job_title
        string timezone
    }
    ORGANIZATION {
        bigint id PK
        string name UK
        string slug UK
        bigint owner FK
        json settings
    }
    ORGANIZATION_MEMBER {
        bigint id PK
        bigint organization FK
        bigint user FK
        string role
    }
    WORKSPACE {
        bigint id PK
        bigint organization FK
        string name
        string slug
    }
    TEAM {
        bigint id PK
        bigint workspace FK
        string name
        bigint lead FK
    }
    PROJECT {
        bigint id PK
        bigint organization FK
        bigint workspace FK
        string code
        string name
        string status
        date start_date
        date end_date
    }
    PROJECT_MEMBER {
        bigint id PK
        bigint project FK
        bigint user FK
        string role
    }
    MILESTONE {
        bigint id PK
        bigint project FK
        string title
        date due_date
        string status
    }
    TASK {
        bigint id PK
        bigint organization FK
        bigint project FK
        bigint milestone FK
        string title
        string status
        string priority
        bigint assignee FK
        date due_date
        decimal estimate_hours
        int position
    }
    TASK_COMMENT {
        bigint id PK
        bigint task FK
        bigint author FK
        text body
        json mentions
    }
    TASK_ATTACHMENT {
        bigint id PK
        bigint task FK
        bigint uploader FK
        string original_name
        int size_bytes
    }
    TASK_ACTIVITY {
        bigint id PK
        bigint organization FK
        bigint project FK
        bigint task FK
        bigint actor FK
        string verb
        json metadata
    }
    TIME_ENTRY {
        bigint id PK
        bigint task FK
        bigint user FK
        datetime started_at
        datetime ended_at
        int duration_seconds
        boolean is_running
    }
    NOTIFICATION {
        bigint id PK
        bigint recipient FK
        bigint organization FK
        string kind
        string title
        datetime read_at
    }
    PROJECT_REPORT {
        bigint id PK
        bigint project FK
        date period_start
        date period_end
        json metrics
    }
    AUDIT_LOG {
        bigint id PK
        bigint organization FK
        bigint actor FK
        string action
        string entity_type
        json changes
    }
```

## Integrity rules

- A user has exactly one membership row per organization.
- A project code is unique within an organization.
- Workspace and team names are unique within their parent.
- Only one running timer is allowed per user.
- Tasks inherit their organization from the project.
- Attachments are size-limited and extension-validated before storage.
