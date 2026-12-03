import json
import uuid

from fastapi import HTTPException

from core.database import get_db
from core.workflow import invalidate_downstream


def encode(data):

    return json.dumps(
        data,
        ensure_ascii=False
    )


def get_project_data(project_id):

    with get_db() as db:

        project = db.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if not project:

            raise HTTPException(
                status_code=404,
                detail="Production not found."
            )

        return dict(project)


def get_screenplay(project_id):

    get_project_data(project_id)

    with get_db() as db:

        record = db.execute(
            """
            SELECT *
            FROM department_versions
            WHERE project_id = ?
            AND department = 'screenwriter'
            ORDER BY version DESC
            LIMIT 1
            """,
            (project_id,)
        ).fetchone()

        if not record:

            raise HTTPException(
                status_code=404,
                detail="No screenplay generated yet."
            )

        result = json.loads(record["content"])

        result["version"] = record["version"]

        state = db.execute(
            """
            SELECT status, approved_version
            FROM department_states
            WHERE project_id = ?
            AND department = 'screenwriter'
            """,
            (project_id,)
        ).fetchone()

        result["status"] = state["status"]

        result["approved_version"] = state[
            "approved_version"
        ]

        return result


def create_screenplay_snapshot(
    db,
    project_id,
    story_bible,
    outline,
    feedback=""
):

    rows = db.execute(
        """
        SELECT *
        FROM screenplay_scenes
        WHERE project_id = ?
        ORDER BY scene_number
        """,
        (project_id,)
    ).fetchall()

    scenes = []

    for row in rows:

        scene = json.loads(row["content"])

        scene["id"] = row["id"]
        scene["version"] = row["version"]

        scenes.append(scene)

    if len(scenes) != len(outline):

        raise ValueError(
            "Cannot publish an incomplete screenplay."
        )

    state = db.execute(
        """
        SELECT current_version
        FROM department_states
        WHERE project_id = ?
        AND department = 'screenwriter'
        """,
        (project_id,)
    ).fetchone()

    version = state["current_version"] + 1

    screenplay = {
        "project_id": project_id,
        "version": version,
        "story_bible": story_bible,
        "outline": outline,
        "scenes": scenes,
        "total_scenes": len(scenes),
        "target_duration_seconds": sum(
            scene["estimated_duration"]
            for scene in scenes
        )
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
            "screenwriter",
            version,
            encode(screenplay),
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
        AND department = 'screenwriter'
        """,
        (version, project_id)
    )

    db.execute(
        """
        UPDATE projects
        SET current_stage = 'screenwriter',
            status = 'in_progress',
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (project_id,)
    )

    invalidate_downstream(
        db,
        project_id,
        "screenwriter"
    )

    screenplay["status"] = "review"

    return screenplay


def save_initial_screenplay(
    project_id,
    story_bible,
    outline,
    scenes,
    expected_version=None,
    feedback="Initial screenplay generation"
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        existing = db.execute(
            """
            SELECT id
            FROM screenplay_scenes
            WHERE project_id = ?
            LIMIT 1
            """,
            (project_id,)
        ).fetchone()

        state = db.execute("SELECT current_version FROM department_states WHERE project_id=? AND department='screenwriter'", (project_id,)).fetchone()
        if state is None:
            raise HTTPException(404, "Project not found.")
        if expected_version is None:
            if existing or state["current_version"]:
                raise HTTPException(409, "Screenplay already exists.")
        elif state["current_version"] != expected_version:
            raise HTTPException(409, "Draft changed during generation. Start a new draft.")
        if not scenes or len(scenes) != len(outline):
            raise ValueError("Cannot publish an incomplete screenplay.")
        if existing:
            db.execute("DELETE FROM scene_revisions WHERE scene_id IN (SELECT id FROM screenplay_scenes WHERE project_id=?)", (project_id,))
            db.execute("DELETE FROM screenplay_scenes WHERE project_id=?", (project_id,))

        for scene in scenes:

            scene_id = str(uuid.uuid4())

            scene["id"] = scene_id
            scene["version"] = 1

            db.execute(
                """
                INSERT INTO screenplay_scenes (
                    id,
                    project_id,
                    scene_number,
                    heading,
                    content,
                    estimated_duration,
                    version
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scene_id,
                    project_id,
                    scene["scene_number"],
                    scene["heading"],
                    encode(scene),
                    scene["estimated_duration"],
                    1
                )
            )

            db.execute(
                """
                INSERT INTO scene_revisions (
                    id,
                    scene_id,
                    version,
                    heading,
                    content,
                    feedback
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    scene_id,
                    1,
                    scene["heading"],
                    encode(scene),
                    "Original screenplay"
                )
            )

        return create_screenplay_snapshot(
            db,
            project_id,
            story_bible,
            outline,
            feedback
        )


def save_scene_revision(
    project_id,
    scene_number,
    revised_scene,
    feedback,
    expected_version
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        current = db.execute(
            """
            SELECT *
            FROM screenplay_scenes
            WHERE project_id = ?
            AND scene_number = ?
            """,
            (project_id, scene_number)
        ).fetchone()

        if not current:

            raise HTTPException(
                status_code=404,
                detail="Scene not found."
            )

        snapshot = db.execute(
            """
            SELECT version, content
            FROM department_versions
            WHERE project_id = ?
            AND department = 'screenwriter'
            ORDER BY version DESC
            LIMIT 1
            """,
            (project_id,)
        ).fetchone()

        if snapshot["version"] != expected_version:

            raise HTTPException(
                status_code=409,
                detail="Screenplay changed during revision."
            )

        previous = json.loads(snapshot["content"])

        new_version = current["version"] + 1

        revised_scene["id"] = current["id"]

        revised_scene["scene_number"] = scene_number

        revised_scene["version"] = new_version

        db.execute(
            """
            UPDATE screenplay_scenes
            SET heading = ?,
                content = ?,
                estimated_duration = ?,
                version = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                revised_scene["heading"],
                encode(revised_scene),
                revised_scene["estimated_duration"],
                new_version,
                current["id"]
            )
        )

        db.execute(
            """
            INSERT INTO scene_revisions (
                id,
                scene_id,
                version,
                heading,
                content,
                feedback
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                current["id"],
                new_version,
                revised_scene["heading"],
                encode(revised_scene),
                feedback
            )
        )

        return create_screenplay_snapshot(
            db,
            project_id,
            previous["story_bible"],
            previous["outline"],
            feedback
        )


def get_scene_history(project_id, scene_number):

    with get_db() as db:

        scene = db.execute(
            """
            SELECT id
            FROM screenplay_scenes
            WHERE project_id = ?
            AND scene_number = ?
            """,
            (project_id, scene_number)
        ).fetchone()

        if not scene:

            raise HTTPException(
                status_code=404,
                detail="Scene not found."
            )

        rows = db.execute(
            """
            SELECT *
            FROM scene_revisions
            WHERE scene_id = ?
            ORDER BY version DESC
            """,
            (scene["id"],)
        ).fetchall()

        history = []

        for row in rows:

            item = dict(row)

            item["content"] = json.loads(
                item["content"]
            )

            history.append(item)

        return history

def get_screenplay_version(project_id, version):

    get_project_data(project_id)

    with get_db() as db:

        record = db.execute(
            """
            SELECT *
            FROM department_versions
            WHERE project_id = ?
            AND department = 'screenwriter'
            AND version = ?
            """,
            (project_id, version)
        ).fetchone()

        if not record:

            raise HTTPException(
                status_code=404,
                detail="Screenplay version not found."
            )

        screenplay = json.loads(
            record["content"]
        )

        screenplay["version"] = record["version"]

        screenplay["created_at"] = record[
            "created_at"
        ]

        screenplay["feedback"] = record[
            "feedback"
        ]

        return screenplay


def get_screenplay_versions(project_id):

    get_project_data(project_id)

    with get_db() as db:

        records = db.execute(
            """
            SELECT
                version,
                feedback,
                created_at
            FROM department_versions
            WHERE project_id = ?
            AND department = 'screenwriter'
            ORDER BY version DESC
            """,
            (project_id,)
        ).fetchall()

        return [
            dict(record)
            for record in records
        ]