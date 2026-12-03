# CineCrew deployment preparation

Local development remains unchanged. Back up backend/data and backend/documents before applying. Do not overwrite existing .env.local files. This patch does not migrate existing data or deploy a service.

## Backend
Use a single long-running Python process, one replica, and a persistent mounted disk. Install requirements.txt in a fresh environment and run pip check and pip audit. Start from backend with `python start_production.py`. Set PORT as supplied by host. Health probe: /healthz (database connectivity, not AI readiness).

Set CINECREW_DATA_DIR to an absolute mounted persistent directory, CINECREW_SECURE_COOKIE=1, CINECREW_ALLOWED_ORIGINS to the exact HTTPS frontend origin, FIREBASE_PROJECT_ID, CINECREW_ADMIN_UID, FIREBASE_SERVICE_ACCOUNT_JSON (entire replacement service account JSON as a secret), GEMINI_API_KEY, POLLINATIONS_API_KEY, CINECREW_GEMINI_MODEL (verify model ID), CINECREW_IMAGE_PROVIDER=pollinations, CINECREW_IMAGE_MODEL=flux. Never put private credentials in VITE_ variables. Production mode rejects missing storage path and insecure cookie/origin configuration, but cannot verify the mount is durable. Existing saved AI settings take precedence over defaults. Configure global allowances before public access.

## Frontend
Set VITE_FIREBASE_API_KEY and VITE_FIREBASE_APP_ID, and optionally project ID/auth domain, in Vercel build environment. Root directory frontend, build npm run build, output dist. Once backend HTTPS URL is known, copy frontend/vercel.json.example to frontend/vercel.json and replace YOUR-BACKEND-HOST. Keep browser API requests same-origin so session cookies work. Add actual frontend hostname to Firebase authorized domains. Do not deploy the placeholder. Verify proxy forwards cookies, Origin, PDFs and streaming responses; proxy request timeouts may affect long requests. If unsuitable, use a same-origin reverse proxy on the backend host instead.

## Release gates
Verify clean dependency installation, frontend build, login/logout, two-user isolation, admin-only routes, AI quotas, generation/cancellation, PDF and storyboard downloads, persistence across restart and redeploy, and recovery. Check actual upload storage and backup/restore separately. Firestore snapshots are not a full replacement for a durable volume. No hosting provider or price has been verified. Do not expose a production service before these checks pass.
