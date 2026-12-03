# CineCrew

**From story idea to production-ready planning — one AI-assisted filmmaking workspace.**

CineCrew is a local-first, single-user production studio for independent filmmakers. It combines specialized AI departments with human approval gates, editable deliverables and persistent project records. Built with React, FastAPI, SQLite and configurable AI providers.

## Features

| Workspace | Capabilities |
|---|---|
| Writers’ Room | Story bible, scene outline, screenplay generation, scene revisions, import and PDF export |
| Director’s Desk | Creative vision, performance, blocking, costume and set direction |
| Cinematography | Shot lists, technical plans, equipment and lighting diagrams |
| Storyboard | Shot-linked visual frames, manual uploads and Pollinations image generation |
| Producer’s Office | INR budgets, cast and crew, bookings, tasks, schedules and payment records |
| Documentation | Budget reports, agreements, call sheets, custom documents and email drafts |
| AI Settings | Department routing, model tests, optional fallback and usage tracking |

## Workflow

```mermaid
flowchart LR
 A[Project brief] --> B[Writers Room]
 B -->|Approve| C[Director Desk]
 C -->|Approve| D[Cinematography]
 D -->|Approve| E[Producer Office]
 D --> F[Visual storyboard]
 E -->|Approve| G[Documentation]
 G --> H[PDFs and email drafts]
```

## Technology

React 19, Vite 8, JavaScript, CSS, Lucide, Recharts; Python 3.13, FastAPI, Pydantic, SQLite, LangGraph (legacy orchestration), HTTPX, ReportLab and Pillow. Gemini is the recommended text provider; Pollinations is the recommended image provider. Ollama is optional.

## Getting started

See [Installation](INSTALLATION.md) for Windows setup, [Architecture](ARCHITECTURE.md) for design, [API](API.md) for endpoint discovery and [Security](SECURITY.md) for deployment boundaries.

## Release verification

On the developer's Windows environment: production build succeeded in 13.29 seconds; npm audit and pip-audit reported no known vulnerabilities after updating pip; Python compilation and dependency checks passed. Main JS chunk: 555.33 kB minified (174.78 kB gzip), with separate department chunks. These are historical observations, not guaranteed benchmarks. Manual stability testing was reported complete; no automated end-to-end coverage claim is made.

## Limitations

Local single-user application, not a hardened public service. AI output requires human review; provider quotas and costs vary. Runtime estimates are approximate. Agreement templates need legal review. Payments and bookings are records, not transactions. Gmail drafts require manual attachments and sending. Remote cancellation may not stop provider-side processing.

## License

No license is granted by this documentation. The repository owner must choose a license before offering reuse rights.
