
import json
import uuid

from fastapi import HTTPException

from core.database import get_db
from core.workflow import (
    ensure_department_unlocked,
    invalidate_downstream
)

from cinematography.storage import read_context


def read_producer_context(db, project_id):

    ensure_department_unlocked(
        db,
        project_id,
        "producer"
    )

    context = read_context(
        db,
        project_id
    )

    project = context["project"]
    screenplay = context["screenplay"]
    treatment = context["treatment"]

    record = db.execute(
        """
        SELECT v.version, v.content
        FROM department_versions v
        JOIN department_states s
            ON v.project_id = s.project_id
            AND v.department = s.department
            AND v.version = s.approved_version
        WHERE v.project_id = ?
        AND v.department = 'cinematographer'
        AND s.status = 'approved'
        """,
        (project_id,)
    ).fetchone()

    if not record:

        raise HTTPException(
            409,
            "No approved cinematography plan found."
        )

    cinematography = json.loads(
        record["content"]
    )

    cinematography["version"] = record["version"]

    if (
        cinematography.get(
            "source_screenplay_version"
        ) != screenplay["version"]
    ):

        raise HTTPException(
            409,
            "Cinematography screenplay version is outdated."
        )

    if (
        cinematography.get(
            "source_director_version"
        ) != treatment["version"]
    ):

        raise HTTPException(
            409,
            "Cinematography director version is outdated."
        )

    expected_scenes = [
        scene["scene_number"]
        for scene in screenplay["scenes"]
    ]

    received_scenes = [
        scene["scene_number"]
        for scene in cinematography.get("scenes", [])
    ]

    if expected_scenes != received_scenes:

        raise HTTPException(
            409,
            "Cinematography plan is incomplete."
        )

    if any(
        not scene.get("shots")
        for scene in cinematography["scenes"]
    ):

        raise HTTPException(
            409,
            "One or more scenes contain no shots."
        )

    department = db.execute(
        """
        SELECT *
        FROM department_states
        WHERE project_id = ?
        AND department = 'producer'
        """,
        (project_id,)
    ).fetchone()

    if not department:

        raise HTTPException(
            404,
            "Producer department not found."
        )

    return {
        "project": project,
        "screenplay": screenplay,
        "treatment": treatment,
        "cinematography": cinematography,
        "department": dict(department)
    }


def get_producer_context(project_id):

    with get_db() as db:

        db.execute("BEGIN")

        return read_producer_context(
            db,
            project_id
        )


def get_production_plan(project_id):

    with get_db() as db:

        db.execute("BEGIN")

        project = db.execute(
            """
            SELECT id
            FROM projects
            WHERE id = ?
            """,
            (project_id,)
        ).fetchone()

        if not project:

            raise HTTPException(
                404,
                "Production not found."
            )

        state = db.execute(
            """
            SELECT *
            FROM department_states
            WHERE project_id = ?
            AND department = 'producer'
            """,
            (project_id,)
        ).fetchone()

        if not state:

            raise HTTPException(
                404,
                "Producer department not found."
            )

        record = db.execute(
            """
            SELECT *
            FROM department_versions
            WHERE project_id = ?
            AND department = 'producer'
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
                "version": 0,
                "status": state["status"],
                "approved_version": None,
                "plan": None
            }

        result = json.loads(
            record["content"]
        )

        result.update({
            "version": record["version"],
            "status": state["status"],
            "approved_version": state[
                "approved_version"
            ]
        })

        return result


def save_production_plan(
    project_id,
    screenplay_version,
    director_version,
    cinematography_version,
    plan,
    expected_version,
    feedback=""
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db,
            project_id
        )

        screenplay = context["screenplay"]
        treatment = context["treatment"]
        cinematography = context["cinematography"]
        state = context["department"]

        if screenplay["version"] != screenplay_version:

            raise HTTPException(
                409,
                "Approved screenplay has changed."
            )

        if treatment["version"] != director_version:

            raise HTTPException(
                409,
                "Approved director treatment has changed."
            )

        if (
            cinematography["version"]
            != cinematography_version
        ):

            raise HTTPException(
                409,
                "Approved cinematography has changed."
            )

        if state["current_version"] != expected_version:

            raise HTTPException(
                409,
                "Production plan version has changed."
            )

        if state["status"] == "approved":

            raise HTTPException(
                409,
                "Production plan is already approved."
            )

        if not isinstance(plan, dict) or not plan:

            raise ValueError(
                "Production plan cannot be empty."
            )

        version = expected_version + 1

        result = {
            "project_id": project_id,
            "version": version,
            "source_screenplay_version": screenplay_version,
            "source_director_version": director_version,
            "source_cinematography_version": cinematography_version,
            "plan": plan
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
                "producer",
                version,
                json.dumps(
                    result,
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
            AND department = 'producer'
            """,
            (
                version,
                project_id
            )
        )

        db.execute(
            """
            UPDATE projects
            SET current_stage = 'producer',
                status = 'in_progress',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (project_id,)
        )

        invalidate_downstream(
            db,
            project_id,
            "producer"
        )

        result["status"] = "review"
        result["approved_version"] = None

        return result


def get_producer_versions(project_id):

    with get_db() as db:

        records = db.execute(
            """
            SELECT
                version,
                feedback,
                created_at
            FROM department_versions
            WHERE project_id = ?
            AND department = 'producer'
            ORDER BY version DESC
            """,
            (project_id,)
        ).fetchall()

        return [
            dict(record)
            for record in records
        ]


def get_producer_version(project_id, version):

    with get_db() as db:

        record = db.execute(
            """
            SELECT *
            FROM department_versions
            WHERE project_id = ?
            AND department = 'producer'
            AND version = ?
            """,
            (
                project_id,
                version
            )
        ).fetchone()

        if not record:

            raise HTTPException(
                404,
                "Production plan version not found."
            )

        result = json.loads(
            record["content"]
        )

        result.update({
            "version": record["version"],
            "feedback": record["feedback"],
            "created_at": record["created_at"]
        })

        return result
