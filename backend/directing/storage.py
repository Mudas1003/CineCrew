
import json
import uuid

from fastapi import HTTPException

from core.database import get_db

from core.workflow import (
    ensure_department_unlocked,
    invalidate_downstream
)


def read_approved_screenplay(db, project_id):

    ensure_department_unlocked(
        db,
        project_id,
        "director"
    )

    record = db.execute(
        """
        SELECT v.version, v.content
        FROM department_versions v
        JOIN department_states s
            ON v.project_id = s.project_id
            AND v.department = s.department
            AND v.version = s.approved_version
        WHERE v.project_id = ?
        AND v.department = 'screenwriter'
        AND s.status = 'approved'
        """,
        (project_id,)
    ).fetchone()

    if not record:

        raise HTTPException(
            status_code=409,
            detail="No approved screenplay found."
        )

    screenplay = json.loads(record["content"])

    screenplay["version"] = record["version"]

    if not screenplay.get("scenes"):

        raise HTTPException(
            status_code=409,
            detail="Approved screenplay contains no scenes."
        )

    return screenplay


def get_director_context(project_id):

    with get_db() as db:

        db.execute("BEGIN")

        project = db.execute(
            """
            SELECT *
            FROM projects
            WHERE id = ?
            """,
            (project_id,)
        ).fetchone()

        if not project:

            raise HTTPException(
                status_code=404,
                detail="Production not found."
            )

        screenplay = read_approved_screenplay(
            db,
            project_id
        )

        department = db.execute(
            """
            SELECT *
            FROM department_states
            WHERE project_id = ?
            AND department = 'director'
            """,
            (project_id,)
        ).fetchone()

        if not department:

            raise HTTPException(
                status_code=404,
                detail="Director department not found."
            )

        return {
            "project": dict(project),
            "screenplay": screenplay,
            "department": dict(department)
        }


def get_director_treatment(project_id):

    with get_db() as db:

        db.execute("BEGIN")

        project = db.execute(
            "SELECT id FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if not project:

            raise HTTPException(
                status_code=404,
                detail="Production not found."
            )

        state = db.execute(
            """
            SELECT *
            FROM department_states
            WHERE project_id = ?
            AND department = 'director'
            """,
            (project_id,)
        ).fetchone()

        if not state:

            raise HTTPException(
                status_code=404,
                detail="Director department not found."
            )

        record = db.execute(
            """
            SELECT *
            FROM department_versions
            WHERE project_id = ?
            AND department = 'director'
            AND version = ?
            """,
            (
                project_id,
                state["current_version"]
            )
        ).fetchone()

        if not record:

            return {
                "project_id": project_id,
                "status": state["status"],
                "version": 0,
                "approved_version": None,
                "vision": None,
                "scenes": []
            }

        treatment = json.loads(record["content"])

        treatment["version"] = record["version"]

        treatment["status"] = state["status"]

        treatment["approved_version"] = state[
            "approved_version"
        ]

        return treatment


def save_director_treatment(
    project_id,
    screenplay_version,
    vision,
    scenes,
    expected_version,
    feedback=""
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        screenplay = read_approved_screenplay(
            db,
            project_id
        )

        if screenplay["version"] != screenplay_version:

            raise HTTPException(
                status_code=409,
                detail=(
                    "The approved screenplay changed "
                    "during direction generation."
                )
            )

        state = db.execute(
            """
            SELECT *
            FROM department_states
            WHERE project_id = ?
            AND department = 'director'
            """,
            (project_id,)
        ).fetchone()

        if not state:

            raise HTTPException(
                status_code=404,
                detail="Director department not found."
            )

        if state["current_version"] != expected_version:

            raise HTTPException(
                status_code=409,
                detail="Director treatment has changed."
            )

        if not isinstance(vision, dict) or not vision:

            raise ValueError(
                "Creative vision cannot be empty."
            )

        if not isinstance(scenes, list):

            raise ValueError(
                "Scene direction must be a list."
            )

        expected_scenes = [
            scene["scene_number"]
            for scene in screenplay["scenes"]
        ]

        received_scenes = [
            scene["scene_number"]
            for scene in scenes
        ]

        if expected_scenes != received_scenes:

            raise ValueError(
                "Direction must cover every screenplay "
                "scene in the correct order."
            )

        version = state["current_version"] + 1

        treatment = {
            "project_id": project_id,
            "version": version,
            "source_screenplay_version": screenplay_version,
            "vision": vision,
            "scenes": scenes,
            "total_scenes": len(scenes)
        }

        db.execute(
            """
            INSERT INTO department_versions (
                id,
                project_id,
                department,
                version,
                content,
                feedback
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                project_id,
                "director",
                version,
                json.dumps(
                    treatment,
                    ensure_ascii=False
                ),
                feedback
            )
        )

        db.execute(
            """
            UPDATE department_states
            SET current_version = ?,
                status = 'review',
                approved_version = NULL,
                approved_at = NULL
            WHERE project_id = ?
            AND department = 'director'
            """,
            (version, project_id)
        )

        db.execute(
            """
            UPDATE projects
            SET current_stage = 'director',
                status = 'in_progress',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (project_id,)
        )

        invalidate_downstream(
            db,
            project_id,
            "director"
        )

        treatment["status"] = "review"
        treatment["approved_version"] = None

        return treatment


def get_director_versions(project_id):

    with get_db() as db:

        records = db.execute(
            """
            SELECT
                version,
                feedback,
                created_at
            FROM department_versions
            WHERE project_id = ?
            AND department = 'director'
            ORDER BY version DESC
            """,
            (project_id,)
        ).fetchall()

        return [
            dict(record)
            for record in records
        ]


def get_director_version(project_id, version):

    with get_db() as db:

        record = db.execute(
            """
            SELECT *
            FROM department_versions
            WHERE project_id = ?
            AND department = 'director'
            AND version = ?
            """,
            (project_id, version)
        ).fetchone()

        if not record:

            raise HTTPException(
                status_code=404,
                detail="Director version not found."
            )

        treatment = json.loads(record["content"])

        treatment["version"] = record["version"]
        treatment["feedback"] = record["feedback"]
        treatment["created_at"] = record["created_at"]

        return treatment
