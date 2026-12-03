import uuid
from core.firebase_auth import uid_context

from fastapi import APIRouter, HTTPException

from core.database import get_db
from core.workflow import (
    DEPARTMENTS,
    get_next_department,
    ensure_department_unlocked
)

from schemas import (
    CreateProjectRequest,
    DepartmentApprovalRequest
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Production Projects"]
)


def fetch_project(db, project_id):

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

    departments = db.execute(
        """
        SELECT *
        FROM department_states
        WHERE project_id = ?
        """,
        (project_id,)
    ).fetchall()

    department_map = {
        item["department"]: dict(item)
        for item in departments
    }

    result = dict(project)

    result["departments"] = [
        department_map[name]
        for name in DEPARTMENTS
        if name in department_map
    ]

    return result


@router.post("", status_code=201)
async def create_project(request: CreateProjectRequest):

    owner_uid = uid_context.get()
    project_id = str(uuid.uuid4())

    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT count(*) FROM projects WHERE owner_uid=? AND date(created_at)=date('now')", (owner_uid,)).fetchone()[0] >= 5:
            raise HTTPException(429,"Daily production creation limit reached (UTC).")

        db.execute(
            """
            INSERT INTO projects (
                id,
                title,
                genre,
                story,
                budget,
                runtime,
                production_type,
                screenplay_language,
                dialogue_language,
                creative_instructions, owner_uid
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                request.title,
                request.genre,
                request.story,
                request.budget,
                request.runtime,
                request.production_type,
                request.screenplay_language,
                request.dialogue_language,
                request.creative_instructions, owner_uid
            )
        )

        for department in DEPARTMENTS:

            status = (
                "ready"
                if department == "screenwriter"
                else "pending"
            )

            db.execute(
                """
                INSERT INTO department_states (
                    project_id,
                    department,
                    status
                )
                VALUES (?, ?, ?)
                """,
                (
                    project_id,
                    department,
                    status
                )
            )

        project = fetch_project(db, project_id)

    return {
        "status": "success",
        "message": "Production created successfully.",
        "data": project
    }


@router.get("")
async def list_projects():

    with get_db() as db:

        projects = db.execute(
            """
            SELECT id
            FROM projects
            WHERE owner_uid = ?
            ORDER BY created_at DESC
            """, (uid_context.get(),)
        ).fetchall()

        result = [
            fetch_project(db, project["id"])
            for project in projects
        ]

    return {
        "status": "success",
        "total": len(result),
        "data": result
    }


@router.get("/{project_id}")
async def get_project(project_id: str):

    with get_db() as db:

        project = fetch_project(
            db,
            project_id
        )

    return {
        "status": "success",
        "data": project
    }


@router.post("/{project_id}/approve")
async def approve_department(
    project_id: str,
    request: DepartmentApprovalRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        fetch_project(db, project_id)

        ensure_department_unlocked(
            db,
            project_id,
            request.department
        )

        department = db.execute(
            """
            SELECT *
            FROM department_states
            WHERE project_id = ?
            AND department = ?
            """,
            (
                project_id,
                request.department
            )
        ).fetchone()

        if not department:

            raise HTTPException(
                status_code=404,
                detail="Department not found."
            )

        if department["status"] != "review":

            raise HTTPException(
                status_code=409,
                detail="Department is not ready for approval."
            )

        if department["current_version"] != request.version:

            raise HTTPException(
                status_code=409,
                detail="This version is outdated."
            )

        saved_version = db.execute(
            """
            SELECT id
            FROM department_versions
            WHERE project_id = ?
            AND department = ?
            AND version = ?
            """,
            (
                project_id,
                request.department,
                request.version
            )
        ).fetchone()

        if not saved_version:

            raise HTTPException(
                status_code=409,
                detail="No generated version found."
            )

        if request.department == "producer":
            from producing.approval import validate_producer_approval
            validate_producer_approval(db, project_id)

        db.execute(
            """
            UPDATE department_states
            SET status = 'approved',
                approved_version = ?,
                approved_at = CURRENT_TIMESTAMP
            WHERE project_id = ?
            AND department = ?
            """,
            (
                request.version,
                project_id,
                request.department
            )
        )

        next_department = get_next_department(
            request.department
        )

        if next_department in DEPARTMENTS:

            db.execute(
                """
                UPDATE department_states
                SET status = 'ready'
                WHERE project_id = ?
                AND department = ?
                AND status = 'pending'
                """,
                (
                    project_id,
                    next_department
                )
            )

        project_status = (
            "approved"
            if next_department == "documentation"
            else "in_progress"
        )

        db.execute(
            """
            UPDATE projects
            SET current_stage = ?,
                status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                next_department,
                project_status,
                project_id
            )
        )

        project = fetch_project(db, project_id)

    return {
        "status": "success",
        "message": "Department approved successfully.",
        "next_department": next_department,
        "data": project
    }
