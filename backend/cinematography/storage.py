
import json
import uuid

from fastapi import HTTPException
from core.database import get_db
from core.workflow import (
    ensure_department_unlocked,
    invalidate_downstream
)
from directing.storage import read_approved_screenplay


def read_context(db, project_id):

    project = db.execute(
        "SELECT * FROM projects WHERE id = ?",
        (project_id,)
    ).fetchone()

    if not project:
        raise HTTPException(404, "Production not found.")

    ensure_department_unlocked(
        db, project_id, "cinematographer"
    )

    screenplay = read_approved_screenplay(
        db, project_id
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
        AND v.department = 'director'
        AND s.status = 'approved'
        """,
        (project_id,)
    ).fetchone()

    if not record:
        raise HTTPException(
            409, "No approved director treatment found."
        )

    treatment = json.loads(record["content"])
    treatment["version"] = record["version"]

    if treatment.get("source_screenplay_version") != screenplay["version"]:
        raise HTTPException(
            409, "Director treatment is outdated."
        )

    department = db.execute(
        """
        SELECT * FROM department_states
        WHERE project_id = ?
        AND department = 'cinematographer'
        """,
        (project_id,)
    ).fetchone()

    if not department:
        raise HTTPException(
            404, "Cinematography department not found."
        )

    expected = [
        scene["scene_number"]
        for scene in screenplay["scenes"]
    ]

    received = [
        scene["scene_number"]
        for scene in treatment.get("scenes", [])
    ]

    if expected != received:
        raise HTTPException(
            409, "Director treatment is incomplete."
        )

    return {
        "project": dict(project),
        "screenplay": screenplay,
        "treatment": treatment,
        "department": dict(department)
    }


def get_cinematography_context(project_id):

    with get_db() as db:
        db.execute("BEGIN")
        return read_context(db, project_id)


def get_cinematography(project_id):

    with get_db() as db:

        db.execute("BEGIN")

        state = db.execute(
            """
            SELECT * FROM department_states
            WHERE project_id = ?
            AND department = 'cinematographer'
            """,
            (project_id,)
        ).fetchone()

        if not state:
            raise HTTPException(
                404, "Cinematography department not found."
            )

        record = db.execute(
            """
            SELECT * FROM department_versions
            WHERE project_id = ?
            AND department = 'cinematographer'
            AND version = ?
            """,
            (project_id, state["current_version"])
        ).fetchone()

        if not record:
            return {
                "project_id": project_id,
                "version": 0,
                "status": state["status"],
                "approved_version": None,
                "scenes": [],
                "total_scenes": 0,
                "total_shots": 0
            }

        result = json.loads(record["content"])

        result.update({
            "version": record["version"],
            "status": state["status"],
            "approved_version": state["approved_version"]
        })

        return result


def save_cinematography(
    project_id,
    screenplay_version,
    director_version,
    scenes,
    expected_version,
    feedback="",
    technical_plan=None
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_context(db, project_id)

        screenplay = context["screenplay"]
        treatment = context["treatment"]
        state = context["department"]

        if screenplay["version"] != screenplay_version:
            raise HTTPException(
                409, "Approved screenplay has changed."
            )

        if treatment["version"] != director_version:
            raise HTTPException(
                409, "Approved director treatment has changed."
            )

        if state["current_version"] != expected_version:
            raise HTTPException(
                409, "Cinematography version has changed."
            )

        if state["status"] == "approved":
            raise HTTPException(
                409, "Cinematography is already approved."
            )

        expected = [
            scene["scene_number"]
            for scene in screenplay["scenes"]
        ]

        received = [
            scene["scene_number"]
            for scene in scenes
        ]

        if expected != received:
            raise ValueError(
                "Shot list must cover every screenplay scene."
            )

        if any(not scene.get("shots") for scene in scenes):
            raise ValueError(
                "Every scene must contain shots."
            )

        version = expected_version + 1

        result = {
            "project_id": project_id,
    "version": version,
    "source_screenplay_version": screenplay_version,
    "source_director_version": director_version,
    "technical_plan": technical_plan or {},
    "scenes": scenes,
    "total_scenes": len(scenes),
    "total_shots": sum(
        len(scene["shots"])
        for scene in scenes
    )
        }

        db.execute(
            """
            INSERT INTO department_versions (
                id, project_id, department,
                version, content, feedback
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                project_id,
                "cinematographer",
                version,
                json.dumps(result, ensure_ascii=False),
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
            AND department = 'cinematographer'
            """,
            (version, project_id)
        )

        db.execute(
            """
            UPDATE projects
            SET current_stage = 'cinematographer',
                status = 'in_progress',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (project_id,)
        )

        invalidate_downstream(
            db, project_id, "cinematographer"
        )

        result["status"] = "review"
        result["approved_version"] = None

        return result


def get_cinematography_versions(project_id):

    with get_db() as db:

        records = db.execute(
            """
            SELECT version, feedback, created_at
            FROM department_versions
            WHERE project_id = ?
            AND department = 'cinematographer'
            ORDER BY version DESC
            """,
            (project_id,)
        ).fetchall()

        return [dict(record) for record in records]


def get_cinematography_version(project_id, version):

    with get_db() as db:

        record = db.execute(
            """
            SELECT * FROM department_versions
            WHERE project_id = ?
            AND department = 'cinematographer'
            AND version = ?
            """,
            (project_id, version)
        ).fetchone()

        if not record:
            raise HTTPException(
                404, "Cinematography version not found."
            )

        result = json.loads(record["content"])

        result.update({
            "version": record["version"],
            "feedback": record["feedback"],
            "created_at": record["created_at"]
        })

        return result
