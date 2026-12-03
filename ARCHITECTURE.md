# Architecture

```mermaid
flowchart TB
 UI[React workspace] --> API[FastAPI routes]
 API --> W[Approval and version workflow]
 API --> J[Department generation jobs]
 W --> DB[(SQLite and local data)]
 J --> R[Model router and LLM wrapper]
 R --> G[Gemini / optional text providers]
 R --> O[Optional Ollama]
 API --> I[Image provider]
 I --> P[Pollinations]
 API --> D[Documentation and ReportLab]
 D --> DB
 D --> UI
 J --> DB
```

## Source map

- `backend/main.py`: application and router registration, startup, legacy streaming workflow.
- `backend/core/`: configuration, database, routing, metrics, cache, workflow, image provider and usage.
- `backend/screenplay/`: planning, story bible, outline, writer, parser, quality, revision, import and formatting.
- `backend/directing/`: vision, scene treatment, jobs and revisions.
- `backend/cinematography/`: shot lists, technical plans, lighting, equipment and exports.
- `backend/producing/`: budget, tasks, cast/crew, bookings, payments, schedule and approval.
- `backend/documentation/`: synchronization, snapshots, agreements, call sheets, email drafts and PDF exports.
- `backend/routes/`: HTTP interface.
- `frontend/src/components/`: department workspaces and producer subcomponents.

## Design decisions

Human approvals gate downstream creative work. Versioned artifacts support revisions; upstream changes can invalidate downstream approvals. Job records track generation progress. The legacy LangGraph pipeline coexists with department-specific generation services; not every department call is a LangGraph node. Financial amounts are tracked in integer paise. Provider routing and local records are persisted separately from secrets. External AI requests may contain project content. The browser is not a secret store. The app is designed for local single-user use, not tenant isolation.
