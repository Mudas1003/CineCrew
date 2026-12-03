# 🎬 CineCrew — AI-Powered Filmmaking Studio

**From the first idea to the final take.**

CineCrew is an AI-powered, multi-agent filmmaking and production management platform designed to help independent filmmakers manage their creative and production workflows within a single workspace.

## Key Features

- **Writers' Room:** Screenplay generation, scene-level revisions, screenplay formatting, version management and PDF exports.
- **Director's Desk:** Creative treatments, character performances, blocking, costumes and visual direction.
- **Cinematography Studio:** Professional shot lists, camera planning, equipment recommendations and lighting diagrams.
- **Visual Storyboard:** AI-generated storyboard frames and visual pre-production planning.
- **Producer's Office:** Budget allocation, cast and crew management, payments, bookings, shooting schedules and production tasks.
- **Documentation Centre:** Production agreements, call sheets, reports and downloadable documents.
- **AI Email Composer:** Professional production correspondence.
- **Google Authentication:** Firebase-powered sign-in and user-specific workspaces.
- **Project Persistence:** SQLite storage, Firestore recovery snapshots and workspace resume.
- **AI Usage Management:** Individual and global generation allowances.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, JavaScript, Vite, CSS |
| Backend | Python, FastAPI |
| AI orchestration | LangGraph |
| Text generation | Google Gemini |
| Image generation | Pollinations AI |
| Optional local inference | Ollama |
| Primary database | SQLite |
| Authentication | Firebase Authentication |
| Recovery storage | Firebase Firestore |
| PDF generation | ReportLab |

## Production Workflow

Story Concept → Screenplay → Director's Treatment → Cinematography → Visual Storyboard → Production Management → Documentation

## Getting Started

### Prerequisites

- Python 3.13
- Node.js 24.12 or newer
- Git
- Firebase project with Google Authentication and Firestore
- Gemini API credentials
- Pollinations API credentials

### Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Configure the backend environment using `.env.local.example` and your own Firebase service account credentials.

Start the backend:

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Configure the Firebase web application credentials in `frontend/.env.local`.

Open `http://localhost:5173`.

## Security

Private API keys and Firebase administrative credentials must remain outside version control. Backend authentication and project ownership checks protect user-specific production records.

## Current Limitations

- AI generation depends on provider availability and usage quotas.
- Firestore recovery currently supports compatible text-based production records.
- Binary asset recovery and comprehensive department editor autosave remain under development.
- Generated legal documents require professional review before execution.

## Vision

CineCrew aims to make professional filmmaking tools more accessible to independent filmmakers by bringing creative development, visual planning and production management into a unified AI-assisted workspace.

---

**CineCrew V1.0**

Built for filmmakers. Powered by AI.