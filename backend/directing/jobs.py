
import asyncio
import json
import time

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.database import get_db

from directing.storage import (
    get_director_context,
    get_director_treatment,
    save_director_treatment
)

from directing.vision import generate_director_vision

from directing.scene_direction import (
    generate_scene_direction
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Director Jobs"]
)

tasks = {}


class DirectorJobRequest(BaseModel):

    mode: Literal[
        "quick",
        "professional"
    ] = "professional"


# ==========================================
# DATABASE
# ==========================================

def init_director_jobs():

    with get_db() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS director_jobs (
                project_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                FOREIGN KEY (project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
        """)

        records = db.execute("""
            SELECT *
            FROM director_jobs
        """).fetchall()

        for record in records:

            job = json.loads(record["payload"])

            if job["status"] in {
                "running",
                "stopping"
            }:

                job.update({
                    "status": "paused",
                    "stage": "Paused",
                    "error": (
                        "Backend restarted. "
                        "Resume to continue."
                    )
                })

                db.execute(
                    """
                    UPDATE director_jobs
                    SET payload = ?
                    WHERE project_id = ?
                    """,
                    (
                        json.dumps(
                            job,
                            ensure_ascii=False
                        ),
                        record["project_id"]
                    )
                )

    print(
        "[DIRECTOR] Job system ready.",
        flush=True
    )


def load_job(project_id):

    with get_db() as db:

        record = db.execute(
            """
            SELECT payload
            FROM director_jobs
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

    if not record:
        return None

    return json.loads(record["payload"])


def save_job(project_id, job):

    job["updated_at"] = time.time()

    with get_db() as db:

        db.execute(
            """
            INSERT INTO director_jobs (
                project_id,
                payload
            )
            VALUES (?, ?)
            ON CONFLICT(project_id)
            DO UPDATE SET
                payload = excluded.payload
            """,
            (
                project_id,
                json.dumps(
                    job,
                    ensure_ascii=False
                )
            )
        )


# ==========================================
# JOB PROGRESS
# ==========================================

def update_progress(job):

    completed = len(job["scenes"])

    total = job["total_scenes"]

    vision_progress = (
        1 if job["vision"] else 0
    )

    job["completed_scenes"] = completed

    job["progress"] = round(
        (
            (vision_progress + completed)
            / (total + 1)
        ) * 100,
        2
    )

    return job


def verify_source(project_id, job):

    context = get_director_context(
        project_id
    )

    if (
        context["screenplay"]["version"]
        != job["screenplay_version"]
    ):

        raise ValueError(
            "Approved screenplay has changed. "
            "Start a new director treatment."
        )

    if (
        context["department"]["current_version"]
        != job["expected_version"]
    ):

        raise ValueError(
            "Director treatment version has changed."
        )

    return context


# ==========================================
# BACKGROUND WORKER
# ==========================================

async def director_worker(
    project_id,
    job
):

    start = time.perf_counter()

    previous_elapsed = job.get(
        "elapsed_seconds", 0
    )

    try:

        context = verify_source(
            project_id,
            job
        )

        project = context["project"]

        screenplay = context["screenplay"]

        scenes = screenplay["scenes"]

        print(
            "\n========== DIRECTOR JOB STARTED ==========",
            flush=True
        )

        # Generate vision only if not already saved.

        if not job["vision"]:

            job["stage"] = "Generating creative vision"

            save_job(project_id, job)

            job["vision"] = (
                await generate_director_vision(
                    project=project,
                    screenplay=screenplay,
                    mode=job["mode"]
                )
            )

            verify_source(project_id, job)

            update_progress(job)

            save_job(project_id, job)

        # Resume from the first unfinished scene.

        for index in range(
            len(job["scenes"]),
            len(scenes)
        ):

            verify_source(project_id, job)

            scene = scenes[index]

            job["stage"] = (
                f"Directing scene "
                f"{index + 1} of {len(scenes)}"
            )

            save_job(project_id, job)

            previous_direction = None

            if job["scenes"]:

                previous = job["scenes"][-1]

                previous_direction = {
                    "scene_number": previous[
                        "scene_number"
                    ],
                    "closing_beat": previous[
                        "closing_beat"
                    ],
                    "continuity_notes": previous[
                        "continuity_notes"
                    ],
                    "costumes": previous[
                        "costumes"
                    ],
                    "makeup_and_hair": previous[
                        "makeup_and_hair"
                    ]
                }

            next_scene = None

            if index + 1 < len(scenes):

                upcoming = scenes[index + 1]

                next_scene = {
                    "scene_number": upcoming[
                        "scene_number"
                    ],
                    "heading": upcoming["heading"],
                    "summary": upcoming.get(
                        "continuity_summary", ""
                    )
                }

            print(
                f"[DIRECTOR] {job['stage']}",
                flush=True
            )

            direction = (
                await generate_scene_direction(
                    project=project,
                    vision=job["vision"],
                    scene=scene,
                    story_bible=screenplay.get(
                        "story_bible", {}
                    ),
                    previous_direction=previous_direction,
                    next_scene=next_scene,
                    mode=job["mode"]
                )
            )

            verify_source(project_id, job)

            job["scenes"].append(direction)

            update_progress(job)

            job["elapsed_seconds"] = round(
                previous_elapsed
                + time.perf_counter()
                - start,
                2
            )

            save_job(project_id, job)

            print(
                f"[DIRECTOR] Saved "
                f"{job['completed_scenes']}/"
                f"{job['total_scenes']} scenes",
                flush=True
            )

        # Publish completed treatment.

        job["stage"] = "Saving director treatment"

        save_job(project_id, job)

        treatment = save_director_treatment(
            project_id=project_id,
            screenplay_version=job[
                "screenplay_version"
            ],
            vision=job["vision"],
            scenes=job["scenes"],
            expected_version=job[
                "expected_version"
            ],
            feedback="AI director treatment generation"
        )

        job.update({
            "status": "completed",
            "stage": "Ready for review",
            "progress": 100,
            "published_version": treatment["version"],
            "error": ""
        })

        print(
            "[DIRECTOR] Treatment completed.",
            flush=True
        )

    except asyncio.CancelledError:

        job.update({
            "status": "paused",
            "stage": "Paused",
            "error": ""
        })

        print(
            "[DIRECTOR] Generation paused.",
            flush=True
        )

    except Exception as exc:

        job.update({
            "status": "failed",
            "error": str(exc)
        })

        print(
            f"[DIRECTOR ERROR] {exc}",
            flush=True
        )

    finally:

        job["elapsed_seconds"] = round(
            previous_elapsed
            + time.perf_counter()
            - start,
            2
        )

        save_job(project_id, job)


# ==========================================
# API: JOB STATUS
# ==========================================

@router.get("/{project_id}/director/job")
async def director_job_status(project_id: str):

    treatment = get_director_treatment(
        project_id
    )

    job = load_job(project_id)

    # Recover if the treatment was saved just
    # before a backend interruption.

    if job and job["status"] != "completed":

        task = tasks.get(project_id)

        active = task and not task.done()

        if (
            not active
            and treatment["version"]
            == job["expected_version"] + 1
            and treatment.get(
                "source_screenplay_version"
            ) == job["screenplay_version"]
            and treatment.get("vision") == job["vision"]
            and treatment.get("scenes") == job["scenes"]
        ):

            job.update({
                "status": "completed",
                "stage": "Ready for review",
                "progress": 100,
                "published_version": treatment["version"],
                "error": ""
            })

            save_job(project_id, job)

    return {
        "status": "success",
        "data": job
    }


# ==========================================
# API: START OR RESUME
# ==========================================

@router.post(
    "/{project_id}/director/job/start",
    status_code=202
)
async def start_director_job(
    project_id: str,
    request: DirectorJobRequest
):

    context = get_director_context(
        project_id
    )

    screenplay = context["screenplay"]

    department = context["department"]

    if department["status"] == "approved":

        raise HTTPException(
            status_code=409,
            detail="Director treatment is already approved."
        )

    if any(
        not task.done()
        for task in tasks.values()
    ):

        raise HTTPException(
            status_code=409,
            detail="Another director job is running."
        )

    # Avoid competing with an active screenplay job.

    from screenplay.jobs import tasks as screenplay_tasks

    if any(
        not task.done()
        for task in screenplay_tasks.values()
    ):

        raise HTTPException(
            status_code=409,
            detail="A screenplay job is currently running."
        )

    job = load_job(project_id)

    if job and job["status"] == "completed":

        job = None

    if job and (
        job["screenplay_version"]
        != screenplay["version"]
        or job["expected_version"]
        != department["current_version"]
    ):

        job = None

    if not job:

        job = {
            "project_id": project_id,
            "mode": request.mode,
            "screenplay_version": screenplay[
                "version"
            ],
            "expected_version": department[
                "current_version"
            ],
            "vision": None,
            "scenes": [],
            "total_scenes": len(
                screenplay["scenes"]
            ),
            "completed_scenes": 0,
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
        director_worker(
            project_id,
            job
        )
    )

    return {
        "status": "success",
        "data": job
    }


# ==========================================
# API: STOP GENERATION
# ==========================================

@router.post("/{project_id}/director/job/stop")
async def stop_director_job(project_id: str):

    job = load_job(project_id)

    if not job:

        raise HTTPException(
            status_code=404,
            detail="Director job not found."
        )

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


# ==========================================
# SHUTDOWN
# ==========================================

async def shutdown_director_jobs():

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
