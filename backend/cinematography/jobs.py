
import asyncio
import json
import time

from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.database import get_db

from cinematography.storage import (
    get_cinematography_context,
    get_cinematography,
    save_cinematography
)

from cinematography.shotlist import (
    generate_scene_shotlist
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Cinematography Jobs"]
)

tasks = {}


class CinematographyJobRequest(BaseModel):

    mode: Literal[
        "quick",
        "professional"
    ] = "professional"


def init_cinematography_jobs():

    with get_db() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS cinematography_jobs (
                project_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                FOREIGN KEY (project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
        """)

        records = db.execute(
            "SELECT * FROM cinematography_jobs"
        ).fetchall()

        for record in records:

            job = json.loads(record["payload"])

            if job["status"] in {"running", "stopping"}:

                job.update({
                    "status": "paused",
                    "stage": "Paused",
                    "error": "Backend restarted. Resume to continue."
                })

                db.execute(
                    """
                    UPDATE cinematography_jobs
                    SET payload = ?
                    WHERE project_id = ?
                    """,
                    (
                        json.dumps(job, ensure_ascii=False),
                        record["project_id"]
                    )
                )

    print(
        "[CINEMATOGRAPHY] Job system ready.",
        flush=True
    )


def load_job(project_id):

    with get_db() as db:

        record = db.execute(
            """
            SELECT payload FROM cinematography_jobs
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

    return json.loads(record["payload"]) if record else None


def save_job(project_id, job):

    job["updated_at"] = time.time()

    with get_db() as db:

        db.execute(
            """
            INSERT INTO cinematography_jobs (
                project_id, payload
            )
            VALUES (?, ?)
            ON CONFLICT(project_id)
            DO UPDATE SET payload = excluded.payload
            """,
            (
                project_id,
                json.dumps(job, ensure_ascii=False)
            )
        )


def update_progress(job):

    job["completed_scenes"] = len(job["scenes"])

    job["total_shots"] = sum(
        len(scene["shots"])
        for scene in job["scenes"]
    )

    job["progress"] = round(
        job["completed_scenes"]
        / max(1, job["total_scenes"]) * 100,
        2
    )


def verify_source(project_id, job):

    context = get_cinematography_context(project_id)

    if context["screenplay"]["version"] != job["screenplay_version"]:
        raise ValueError(
            "Approved screenplay changed. Start a new job."
        )

    if context["treatment"]["version"] != job["director_version"]:
        raise ValueError(
            "Director treatment changed. Start a new job."
        )

    if context["department"]["current_version"] != job["expected_version"]:
        raise ValueError(
            "Cinematography version changed."
        )

    if context["department"]["status"] == "approved":
        raise ValueError(
            "Cinematography is already approved."
        )

    return context


async def cinematography_worker(project_id, job):

    start = time.perf_counter()
    previous_elapsed = job.get("elapsed_seconds", 0)

    try:

        context = verify_source(project_id, job)

        project = context["project"]
        screenplay = context["screenplay"]
        treatment = context["treatment"]

        scenes = screenplay["scenes"]

        directions = {
            scene["scene_number"]: scene
            for scene in treatment["scenes"]
        }

        for index in range(
            len(job["scenes"]),
            len(scenes)
        ):

            verify_source(project_id, job)

            scene = scenes[index]

            job["stage"] = (
                f"Creating shot list for scene "
                f"{index + 1} of {len(scenes)}"
            )

            save_job(project_id, job)

            print(
                f"[CINEMATOGRAPHY] {job['stage']}",
                flush=True
            )

            shotlist = await generate_scene_shotlist(
                project=project,
                scene=scene,
                direction=directions[scene["scene_number"]],
                vision=treatment.get("vision", {}),
                mode=job["mode"]
            )

            verify_source(project_id, job)

            job["scenes"].append(shotlist)

            update_progress(job)

            job["elapsed_seconds"] = round(
                previous_elapsed
                + time.perf_counter() - start,
                2
            )

            save_job(project_id, job)

            print(
                f"[CINEMATOGRAPHY] Saved "
                f"{job['completed_scenes']}/"
                f"{job['total_scenes']} scenes.",
                flush=True
            )

        job["stage"] = "Saving cinematography plan"
        save_job(project_id, job)

        result = save_cinematography(
            project_id=project_id,
            screenplay_version=job["screenplay_version"],
            director_version=job["director_version"],
            scenes=job["scenes"],
            expected_version=job["expected_version"],
            feedback="AI cinematography generation"
        )

        job.update({
            "status": "completed",
            "stage": "Ready for review",
            "progress": 100,
            "published_version": result["version"],
            "error": ""
        })

        print(
            "[CINEMATOGRAPHY] Generation completed.",
            flush=True
        )

    except asyncio.CancelledError:

        job.update({
            "status": "paused",
            "stage": "Paused",
            "error": ""
        })

    except Exception as exc:

        job.update({
            "status": "failed",
            "error": str(exc)
        })

        print(
            f"[CINEMATOGRAPHY ERROR] {exc}",
            flush=True
        )

    finally:

        job["elapsed_seconds"] = round(
            previous_elapsed
            + time.perf_counter() - start,
            2
        )

        save_job(project_id, job)


@router.get("/{project_id}/cinematography/job")
async def cinematography_job_status(project_id: str):

    result = get_cinematography(project_id)
    job = load_job(project_id)

    task = tasks.get(project_id)
    active = task is not None and not task.done()

    if job and not active and job["status"] != "completed":

        if (
            result["version"] == job["expected_version"] + 1
            and result.get("source_screenplay_version")
                == job["screenplay_version"]
            and result.get("source_director_version")
                == job["director_version"]
            and result.get("scenes") == job["scenes"]
        ):

            job.update({
                "status": "completed",
                "stage": "Ready for review",
                "progress": 100,
                "published_version": result["version"],
                "error": ""
            })

            save_job(project_id, job)

    return {
        "status": "success",
        "data": job
    }


@router.post(
    "/{project_id}/cinematography/job/start",
    status_code=202
)
async def start_cinematography_job(
    project_id: str,
    request: CinematographyJobRequest
):

    context = get_cinematography_context(project_id)

    department = context["department"]
    screenplay = context["screenplay"]
    treatment = context["treatment"]

    if department["status"] == "approved":
        raise HTTPException(
            409, "Cinematography is already approved."
        )

    from screenplay.jobs import tasks as screenplay_tasks
    from directing.jobs import tasks as director_tasks

    for group in [
        tasks,
        screenplay_tasks,
        director_tasks
    ]:

        if any(not task.done() for task in group.values()):

            raise HTTPException(
                409, "Another AI generation is running."
            )

    job = load_job(project_id)

    if job and (
        job["status"] == "completed"
        or job["screenplay_version"] != screenplay["version"]
        or job["director_version"] != treatment["version"]
        or job["expected_version"] != department["current_version"]
    ):

        job = None

    if not job:

        job = {
            "project_id": project_id,
            "mode": request.mode,
            "screenplay_version": screenplay["version"],
            "director_version": treatment["version"],
            "expected_version": department["current_version"],
            "scenes": [],
            "total_scenes": len(screenplay["scenes"]),
            "completed_scenes": 0,
            "total_shots": 0,
            "progress": 0,
            "elapsed_seconds": 0,
            "created_at": time.time()
        }

    job.update({
        "status": "running",
        "stage": "Starting",
        "error": ""
    })

    save_job(project_id, job)

    tasks[project_id] = asyncio.create_task(
        cinematography_worker(project_id, job)
    )

    return {
        "status": "success",
        "data": job
    }


@router.post("/{project_id}/cinematography/job/stop")
async def stop_cinematography_job(project_id: str):

    job = load_job(project_id)

    if not job:
        raise HTTPException(404, "Job not found.")

    task = tasks.get(project_id)

    if task and not task.done():

        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass

    job = load_job(project_id)

    if job["status"] == "running":

        job.update({
            "status": "paused",
            "stage": "Paused"
        })

        save_job(project_id, job)

    return {
        "status": "success",
        "data": job
    }


async def shutdown_cinematography_jobs():

    active = [
        task
        for task in tasks.values()
        if not task.done()
    ]

    for task in active:
        task.cancel()

    if active:

        await asyncio.gather(
            *active,
            return_exceptions=True
        )
