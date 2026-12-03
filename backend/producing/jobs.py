
import asyncio
import json

from fastapi import APIRouter, HTTPException

from core.database import get_db

from producing.storage import (
    get_producer_context,
    save_production_plan
)

from producing.planner import (
    generate_production_plan
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Producer Generation Jobs"]
)


tasks = {}


def init_producer_jobs():

    with get_db() as db:

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS producer_jobs (
                project_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
            """
        )

        records = db.execute(
            "SELECT * FROM producer_jobs"
        ).fetchall()

        for record in records:

            payload = json.loads(record["payload"])

            if payload.get("status") in {
                "running", "stopping"
            }:

                payload["status"] = "paused"
                payload["message"] = (
                    "Generation interrupted."
                )

                db.execute(
                    """
                    UPDATE producer_jobs
                    SET payload = ?
                    WHERE project_id = ?
                    """,
                    (
                        json.dumps(
                            payload,
                            ensure_ascii=False
                        ),
                        record["project_id"]
                    )
                )


def load_job(project_id):

    with get_db() as db:

        record = db.execute(
            """
            SELECT payload
            FROM producer_jobs
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

        if not record:
            return None

        return json.loads(record["payload"])


def save_job(project_id, payload):

    with get_db() as db:

        db.execute(
            """
            INSERT INTO producer_jobs (
                project_id, payload
            )
            VALUES (?, ?)
            ON CONFLICT(project_id)
            DO UPDATE SET payload = excluded.payload
            """,
            (
                project_id,
                json.dumps(
                    payload,
                    ensure_ascii=False
                )
            )
        )


async def run_producer_job(
    project_id,
    context,
    payload
):

    async def update_progress(
        stage,
        percentage
    ):

        payload["status"] = "running"
        payload["message"] = stage
        payload["progress"] = min(
            percentage, 99
        )

        save_job(project_id, payload)

    try:

        plan = await asyncio.wait_for(generate_production_plan(
            context,
            progress_callback=update_progress
        ), timeout=600)

        result = save_production_plan(
            project_id=project_id,
            screenplay_version=context[
                "screenplay"
            ]["version"],
            director_version=context[
                "treatment"
            ]["version"],
            cinematography_version=context[
                "cinematography"
            ]["version"],
            plan=plan,
            expected_version=context[
                "department"
            ]["current_version"]
        )

        payload.update({
            "status": "completed",
            "progress": 100,
            "message": "Production plan completed.",
            "version": result["version"],
            "error": None
        })

    except asyncio.CancelledError:

        payload.update({
            "status": "paused",
            "message": "Generation stopped."
        })

        raise

    except Exception as exc:

        message = (
            exc.detail
            if isinstance(exc, HTTPException)
            else ("Production planning timed out after 10 minutes. Check provider quota and retry." if isinstance(exc, asyncio.TimeoutError) else str(exc))
        )

        payload.update({
            "status": "failed",
            "message": "Production generation failed.",
            "error": message
        })

        print(
            f"[PRODUCER JOB ERROR] {message}",
            flush=True
        )

    finally:

        save_job(project_id, payload)

        tasks.pop(project_id, None)


@router.get("/{project_id}/producer/job")
def get_producer_job(project_id: str):

    payload = load_job(project_id)

    if not payload:

        return {
            "project_id": project_id,
            "status": "idle",
            "progress": 0,
            "message": "Ready to generate.",
            "error": None
        }

    return payload


@router.post("/{project_id}/producer/job/start")
async def start_producer_job(project_id: str):

    if any(
        not task.done()
        for task in tasks.values()
    ):

        raise HTTPException(
            409,
            "A producer generation job is already running."
        )

    context = get_producer_context(
        project_id
    )

    if context["department"]["status"] == "approved":

        raise HTTPException(
            409,
            "Production plan is already approved."
        )

    payload = {
        "project_id": project_id,
        "status": "running",
        "progress": 0,
        "message": "Starting production planning.",
        "error": None
    }

    save_job(project_id, payload)

    tasks[project_id] = asyncio.create_task(
        run_producer_job(
            project_id,
            context,
            payload
        )
    )

    return payload


@router.post("/{project_id}/producer/job/stop")
async def stop_producer_job(project_id: str):

    task = tasks.get(project_id)

    if not task or task.done():

        raise HTTPException(
            409,
            "No active producer job found."
        )

    payload = load_job(project_id)

    payload["status"] = "stopping"
    payload["message"] = "Stopping generation."

    save_job(project_id, payload)

    task.cancel()

    await asyncio.gather(
        task,
        return_exceptions=True
    )

    payload = load_job(project_id)

    if payload["status"] == "stopping":

        payload["status"] = "paused"
        payload["message"] = "Generation stopped."

        save_job(project_id, payload)

        tasks.pop(project_id, None)

    return payload


async def shutdown_producer_jobs():

    active_tasks = list(tasks.values())

    for task in active_tasks:
        task.cancel()

    if active_tasks:

        await asyncio.gather(
            *active_tasks,
            return_exceptions=True
        )

    tasks.clear()
