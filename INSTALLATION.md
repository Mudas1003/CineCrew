# Installation

Validated development environment: Windows, Python 3.13 and Vite 8. Use a Node.js version supported by the installed Vite release. Run commands from the repository root unless indicated.

## Backend

```powershell
cd backend
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.local.example .env.local
notepad .env.local
```

Fill in your own Gemini and Pollinations keys. Do not overwrite an existing configured file. Environment variables take precedence over local file values. Start:

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

## Frontend (second terminal, from root)

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. In Settings choose Gemini for text groups, enter a model ID available to your account, test and save. Choose Pollinations / flux for images, test and save. No Ollama installation is required for cloud-only routing, but legacy health checks may mention it. Do not enable local fallback unless Ollama and the selected model are installed.

## Build and preview

```powershell
npm run build
npm run preview -- --host 127.0.0.1
```

Open the displayed preview URL. If API calls fail due to CORS, use the allowed development origin or explicitly add the exact loopback preview origin to backend CORS configuration; do not use a wildcard as a workaround. Keep backend running.

## Data and troubleshooting

Back up backend/data while the server is stopped. Never publish it. A 429 indicates provider quota/rate limiting; check provider dashboard. A 401/403 may indicate credentials or permissions. A 409 may indicate approval prerequisites or active jobs. ENOSPC means free disk space before retrying. API docs: http://127.0.0.1:8000/docs.

The runtime requirements are pinned direct dependencies inferred from source imports and the supplied installed versions. A clean install has not yet been verified. The full environment snapshot is included separately for diagnosis, not as the recommended runtime install. Run pip check and smoke tests after installation.
