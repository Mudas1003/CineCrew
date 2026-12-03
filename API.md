# API reference

Base URL: `http://127.0.0.1:8000`. The running FastAPI application exposes the authoritative schemas and routes at `/docs`, `/redoc` and `/openapi.json`. This is a selected endpoint index, not a complete contract.

| Method | Path |
|---|---|
| GET | `/api/health` |
| GET, POST | `/api/projects` |
| GET | `/api/projects/{project_id}` |
| POST | `/api/projects/{project_id}/approve` |
| POST | `/api/projects/{project_id}/screenplay/generate` |
| GET | `/api/projects/{project_id}/screenplay` |
| GET | `/api/projects/{project_id}/screenplay/versions` |
| GET | `/api/projects/{project_id}/screenplay/export/pdf` |
| GET | `/api/projects/{project_id}/director` |
| GET | `/api/projects/{project_id}/cinematography` |
| GET | `/api/projects/{project_id}/cinematography/export/pdf` |
| GET | `/api/projects/{project_id}/producer` |
| GET | `/api/projects/{project_id}/visual-storyboard` |
| POST | `/api/projects/{project_id}/visual-storyboard/sync` |
| GET | `/api/projects/{project_id}/documents` |
| POST | `/api/projects/{project_id}/documents/sync` |
| GET | `/api/projects/{project_id}/documents/{document_id}/pdf` |
| POST | `/api/projects/{project_id}/emails/generate` |
| GET, PUT | `/api/ai-settings` |
| POST | `/api/ai-settings/test` |
| GET, PUT | `/api/ai-settings/image` |
| POST | `/api/ai-settings/image/test` |

Example read-only health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

Health status is not proof of provider access; use model tests. Inspect OpenAPI for request bodies, status codes and job endpoints. Do not expose this API publicly without authentication and access controls.
