from core.local_config import load_local_config
load_local_config()
from core.deployment import allowed_origins, validate_deployment
validate_deployment()

import time
import asyncio
import httpx

import json
from fastapi.responses import StreamingResponse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from schemas import ProductionRequest
from core.orchestrator import production_graph

from pydantic import BaseModel, Field
from fastapi import HTTPException
from agents.chat import chat_with_agent
from agents.storyboard import storyboard_agent

from core.database import init_db
from routes.projects import router as projects_router

from routes.screenplay import router as screenplay_router

app = FastAPI(
    title="CineCrew",
    description="Multi-agent film production platform",
    version="1.0.0"
)

app.include_router(projects_router)
app.include_router(screenplay_router)


@app.on_event("startup")
async def startup_database():

    init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

generation_lock = asyncio.Lock()


@app.get("/healthz", include_in_schema=False)
def healthz():
    from core.database import get_db
    with get_db() as db:
        db.execute("SELECT 1").fetchone()
    return {"status": "ok"}


@app.get("/")
async def home():

    return {
        "application": "CineCrew",
        "status": "online"
    }


@app.get("/api/health")
async def health():

    from core.model_router import settings, GROUPS
    from core.cloud_ai import key_status
    routes=settings()['routes']; keys=key_status()
    if all(routes.get(g,{}).get('provider') in keys for g in GROUPS):
        ready=all(keys[routes[g]['provider']] for g in GROUPS)
        return {'backend':'online','model_ready':ready,'provider':'cloud','status':'credentials configured' if ready else 'credentials missing','ollama':'not required'}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(
                "http://localhost:11434/api/tags"
            )
            response.raise_for_status()

            models = response.json().get("models", [])

            ready = any(
                model.get("name") == "qwen2.5:1.5b"
                for model in models
            )

        return {
            "backend": "online",
            "ollama": "connected",
            "model": "qwen2.5:1.5b",
            "model_ready": ready,
            "agents": 4
        }

    except Exception:

        return {
            "backend": "online",
            "ollama": "disconnected",
            "model_ready": False
        }


@app.post("/api/production/generate")
async def generate_production(request: ProductionRequest):

    if generation_lock.locked():
        raise HTTPException(
            status_code=409,
            detail="Another production is being generated."
        )

    async with generation_lock:

        start = time.perf_counter()

        try:

            initial_state = {
                **request.model_dump(),
                "revision_count": 0,
                "needs_revision": False,
                "feedback": ""
            }

            result = await production_graph.ainvoke(
                initial_state
            )

            return {
                "status": "success",
                "execution_time": round(
                    time.perf_counter() - start, 2
                ),
                "review_status": (
                    "needs_human_review"
                    if result.get("needs_revision")
                    else "approved_by_agent"
                ),
                "data": result
            }

        except Exception as error:

            raise HTTPException(
                status_code=500,
                detail=str(error)
            )

@app.post("/api/production/stream")
async def stream_production(request: ProductionRequest):

    if generation_lock.locked():
        raise HTTPException(
            status_code=409,
            detail="Another production is being generated."
        )

    async def event_stream():

        async with generation_lock:

            start = time.perf_counter()

            initial_state = {
                **request.model_dump(),
                "revision_count": 0,
                "needs_revision": False,
                "feedback": ""
            }

            agent_names = {
                "screenwriter": "The Screenwriter",
                "director": "The Director",
                "cinematographer": "The Cinematographer",
                "producer": "The Producer"
            }

            results = initial_state.copy()

            def event(data):
                return (
                    f"data: {json.dumps(data)}\n\n"
                )

            try:

                yield event({
                    "type": "started",
                    "message": "Your creative crew is ready."
                })

                yield event({
                    "type": "agent_started",
                    "agent": "screenwriter",
                    "name": agent_names["screenwriter"]
                })

                async for update in production_graph.astream(
                    initial_state,
                    stream_mode="updates"
                ):

                    for agent, output in update.items():

                        results.update(output)

                        yield event({
                            "type": "agent_completed",
                            "agent": agent,
                            "name": agent_names.get(agent, agent),
                            "output": output
                        })

                        next_agent = {
                            "screenwriter": "director",
                            "director": "cinematographer",
                            "cinematographer": "producer"
                        }.get(agent)

                        if next_agent:
                            yield event({
                                "type": "agent_started",
                                "agent": next_agent,
                                "name": agent_names[next_agent]
                            })

                yield event({
                    "type": "completed",
                    "execution_time": round(
                        time.perf_counter() - start, 2
                    ),
                    "review_status": (
                        "needs_human_review"
                        if results.get("needs_revision")
                        else "approved_by_agent"
                    ),
                    "data": results
                })

            except Exception as error:

                yield event({
                    "type": "error",
                    "message": str(error)
                })

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )

class AgentChatRequest(BaseModel):
    agent: str
    message: str = Field(min_length=1, max_length=4000)
    production: dict = Field(default_factory=dict)
    history: list[dict[str, str]] = Field(default_factory=list)


@app.post("/api/agent/chat")
async def agent_chat(request: AgentChatRequest):

    import time

    start = time.perf_counter()

    try:
        response = await chat_with_agent(
            agent=request.agent,
            message=request.message,
            production=request.production,
            history=request.history
        )

        return {
            "status": "success",
            "agent": request.agent,
            "response": response,
            "execution_time": round(
                time.perf_counter() - start, 2
            )
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

class StoryboardRequest(BaseModel):

    title: str
    genre: str = ""
    story: str = ""
    budget: float = 0

    screenplay: str = ""
    direction: str = ""
    cinematography: str = ""


@app.post("/api/storyboard/generate")
async def generate_storyboard(request: StoryboardRequest):

    start = time.perf_counter()

    try:

        result = await storyboard_agent(
            request.model_dump()
        )

        return {
            "status": "success",
            "execution_time": round(
                time.perf_counter() - start, 2
            ),
            "data": result
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

from screenplay.jobs import router as jobs_router, init_jobs, shutdown_jobs
app.include_router(jobs_router)
app.router.add_event_handler("startup", init_jobs)
app.router.add_event_handler("shutdown", shutdown_jobs)

from routes.director import router as director_router

app.include_router(director_router)

from directing.jobs import (
    router as director_jobs_router,
    init_director_jobs,
    shutdown_director_jobs
)

app.include_router(director_jobs_router)

app.router.add_event_handler(
    "startup",
    init_director_jobs
)

app.router.add_event_handler(
    "shutdown",
    shutdown_director_jobs
)

from cinematography.jobs import (
    router as cinematography_jobs_router,
    init_cinematography_jobs,
    shutdown_cinematography_jobs
)

app.include_router(cinematography_jobs_router)

app.router.add_event_handler(
    "startup",
    init_cinematography_jobs
)

app.router.add_event_handler(
    "shutdown",
    shutdown_cinematography_jobs
)

from routes.cinematography import (
    router as cinematography_router
)

app.include_router(cinematography_router)

from routes.producer import router as producer_router

app.include_router(producer_router)

from producing.jobs import (
    router as producer_jobs_router,
    init_producer_jobs,
    shutdown_producer_jobs
)

app.include_router(producer_jobs_router)

app.router.add_event_handler(
    "startup",
    init_producer_jobs
)

app.router.add_event_handler(
    "shutdown",
    shutdown_producer_jobs
)

from producing.tasks import (
    router as production_tasks_router,
    init_production_tasks
)

app.include_router(production_tasks_router)

app.router.add_event_handler(
    "startup",
    init_production_tasks
)

from producing.payments import (
    router as production_payments_router,
    init_production_payments
)

from producing.budget import (
    router as production_budget_router,
    init_production_budget
)

app.include_router(production_payments_router)
app.include_router(production_budget_router)

app.router.add_event_handler(
    "startup",
    init_production_payments
)

app.router.add_event_handler(
    "startup",
    init_production_budget
)

from producing.crew import (
    router as production_crew_router,
    init_production_crew
)

from producing.bookings import (
    router as production_bookings_router,
    init_production_bookings
)

app.include_router(production_crew_router)
app.include_router(production_bookings_router)

app.router.add_event_handler(
    "startup",
    init_production_crew
)

app.router.add_event_handler(
    "startup",
    init_production_bookings
)

from producing.schedule import (
    router as production_schedule_router,
    init_production_schedule
)

app.include_router(production_schedule_router)

app.router.add_event_handler(
    "startup",
    init_production_schedule
)
# Documentation Centre

from routes.documents import (
    router as documents_router
)

from documentation.storage import (
    init_documentation
)

app.include_router(documents_router)

app.router.add_event_handler(
    "startup",
    init_documentation
)

# ==========================================
# PHASE 19 - EMAIL COMPOSER
# ==========================================

from routes.emails import (
    router as emails_router
)

from documentation.email_composer import (
    init_email_composer
)

app.include_router(emails_router)

app.router.add_event_handler(
    "startup",
    init_email_composer
)

# ==========================================
# PHASE 20.9 - AI SETTINGS
# ==========================================

from routes.ai_settings import (
    router as ai_settings_router
)

app.include_router(ai_settings_router)

from routes.visual_storyboard import router as visual_storyboard_router
app.include_router(visual_storyboard_router)

from core.firebase_auth import router as session_router, initialize as initialize_firebase, guard
app.include_router(session_router)
app.router.add_event_handler("startup", initialize_firebase)
app.middleware("http")(guard)

from core.project_sync import router as recovery_router, initialize_sync, shutdown_sync
app.include_router(recovery_router)
app.router.add_event_handler("startup", initialize_sync)
app.router.add_event_handler("shutdown", shutdown_sync)

from core.usage import router as allowances_router
app.include_router(allowances_router)
