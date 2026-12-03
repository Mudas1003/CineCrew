
import json
import uuid

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.database import get_db
from producing.storage import read_producer_context


router = APIRouter(
    prefix="/api/projects",
    tags=["Production Tasks"]
)


TaskPriority = Literal[
    "low",
    "medium",
    "high"
]

TaskStatus = Literal[
    "pending",
    "in_progress",
    "completed",
    "blocked"
]


class CreateTaskRequest(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=200
    )

    category: str = Field(
        default="General",
        max_length=100
    )

    description: str = Field(
        default="",
        max_length=5000
    )

    assigned_to: str = Field(
        default="",
        max_length=200
    )

    due_date: Optional[date] = None

    priority: TaskPriority = "medium"

    status: TaskStatus = "pending"


class UpdateTaskRequest(BaseModel):

    title: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=200
    )

    category: Optional[str] = Field(
        default=None,
        max_length=100
    )

    description: Optional[str] = Field(
        default=None,
        max_length=5000
    )

    assigned_to: Optional[str] = Field(
        default=None,
        max_length=200
    )

    due_date: Optional[date] = None

    priority: Optional[TaskPriority] = None

    status: Optional[TaskStatus] = None


class TaskStatusRequest(BaseModel):

    status: TaskStatus


def init_production_tasks():

    with get_db() as db:

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_task_imports (
                project_id TEXT NOT NULL,
                plan_version INTEGER NOT NULL,
                imported_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                PRIMARY KEY (
                    project_id,
                    plan_version
                ),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_production_task_status
            ON production_tasks(
                project_id,
                status
            )
            """
        )


def ensure_project_exists(db, project_id):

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


def fetch_task(db, project_id, task_id):

    task = db.execute(
        """
        SELECT *
        FROM production_tasks
        WHERE project_id = ?
        AND id = ?
        """,
        (
            project_id,
            task_id
        )
    ).fetchone()

    if not task:

        raise HTTPException(
            404,
            "Production task not found."
        )

    return dict(task)


def get_task_statistics(tasks):

    total = len(tasks)

    completed = sum(
        task["status"] == "completed"
        for task in tasks
    )

    pending = sum(
        task["status"] == "pending"
        for task in tasks
    )

    in_progress = sum(
        task["status"] == "in_progress"
        for task in tasks
    )

    blocked = sum(
        task["status"] == "blocked"
        for task in tasks
    )

    high_priority = sum(
        task["priority"] == "high"
        and task["status"] != "completed"
        for task in tasks
    )

    today = date.today().isoformat()

    overdue = sum(
        bool(task.get("due_date"))
        and task["due_date"] < today
        and task["status"] != "completed"
        for task in tasks
    )

    readiness = (
        round(completed / total * 100, 2)
        if total else 0
    )

    return {
        "total_tasks": total,
        "completed_tasks": completed,
        "pending_tasks": pending,
        "in_progress_tasks": in_progress,
        "blocked_tasks": blocked,
        "high_priority_tasks": high_priority,
        "overdue_tasks": overdue,
        "readiness_percentage": readiness
    }


def fetch_all_tasks(db, project_id):

    records = db.execute(
        """
        SELECT *
        FROM production_tasks
        WHERE project_id = ?
        ORDER BY
            CASE status
                WHEN 'blocked' THEN 1
                WHEN 'in_progress' THEN 2
                WHEN 'pending' THEN 3
                WHEN 'completed' THEN 4
                ELSE 5
            END,
            CASE priority
                WHEN 'high' THEN 1
                WHEN 'medium' THEN 2
                WHEN 'low' THEN 3
                ELSE 4
            END,
            CASE
                WHEN due_date IS NULL THEN 1
                ELSE 0
            END,
            due_date ASC,
            created_at ASC,
            id ASC
        """,
        (project_id,)
    ).fetchall()

    return [
        dict(record)
        for record in records
    ]


def build_task_response(db, project_id):

    tasks = fetch_all_tasks(
        db,
        project_id
    )

    return {
        "project_id": project_id,
        "tasks": tasks,
        "statistics": get_task_statistics(
            tasks
        )
    }


def insert_task(
    db,
    project_id,
    title,
    category="General",
    description="",
    assigned_to="",
    due_date=None,
    priority="medium",
    status="pending"
):

    task_id = str(uuid.uuid4())

    title = title.strip()

    if not title:

        raise HTTPException(
            422,
            "Task title cannot be empty."
        )

    db.execute(
        """
        INSERT INTO production_tasks (
            id,
            project_id,
            title,
            category,
            description,
            assigned_to,
            due_date,
            priority,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            task_id,
            project_id,
            title,
            category,
            description,
            assigned_to,
            due_date,
            priority,
            status
        )
    )

    return fetch_task(
        db,
        project_id,
        task_id
    )


def normalize_ai_text(value, default=""):

    if value is None:
        return default

    if isinstance(value, str):
        return value.strip() or default

    if isinstance(value, list):

        return ", ".join(
            str(item)
            for item in value
        )

    if isinstance(value, dict):

        return json.dumps(
            value,
            ensure_ascii=False
        )

    return str(value)


@router.get("/{project_id}/producer/tasks")
def get_tasks(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        ensure_project_exists(
            db,
            project_id
        )

        return build_task_response(
            db,
            project_id
        )


@router.post("/{project_id}/producer/tasks")
def create_task(
    project_id: str,
    request: CreateTaskRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db,
            project_id
        )

        task = insert_task(
            db=db,
            project_id=project_id,
            title=request.title,
            category=request.category,
            description=request.description,
            assigned_to=request.assigned_to,
            due_date=(
                request.due_date.isoformat()
                if request.due_date else None
            ),
            priority=request.priority,
            status=request.status
        )

        return {
            "message": "Task created successfully.",
            "task": task,
            **build_task_response(
                db,
                project_id
            )
        }


@router.post(
    "/{project_id}/producer/tasks/import"
)
def import_ai_tasks(project_id: str):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db,
            project_id
        )

        state = context["department"]

        if state["status"] not in {
            "review",
            "approved"
        }:

            raise HTTPException(
                409,
                "Generate a current production plan first."
            )

        version = state["current_version"]

        if version <= 0:

            raise HTTPException(
                409,
                "No generated production plan found."
            )

        record = db.execute(
            """
            SELECT content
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
                "Production plan not found."
            )

        result = json.loads(
            record["content"]
        )

        if (
            result.get("source_screenplay_version")
            != context["screenplay"]["version"]
            or result.get("source_director_version")
            != context["treatment"]["version"]
            or result.get("source_cinematography_version")
            != context["cinematography"]["version"]
        ):

            raise HTTPException(
                409,
                "Production plan is outdated."
            )

        imported = db.execute(
            """
            SELECT project_id
            FROM production_task_imports
            WHERE project_id = ?
            AND plan_version = ?
            """,
            (
                project_id,
                version
            )
        ).fetchone()

        if imported:

            return {
                "message": (
                    "Tasks from this version "
                    "have already been imported."
                ),
                "imported_count": 0,
                **build_task_response(
                    db,
                    project_id
                )
            }

        plan = result.get("plan") or {}

        raw_tasks = plan.get("tasks", [])

        if not isinstance(raw_tasks, list):
            raw_tasks = []

        if not raw_tasks:

            raise HTTPException(
                409,
                "No AI-generated tasks found."
            )

        existing_tasks = fetch_all_tasks(
            db,
            project_id
        )

        existing_titles = {
            task["title"].strip().casefold()
            for task in existing_tasks
        }

        imported_count = 0
        skipped_count = 0

        for raw in raw_tasks:

            if not isinstance(raw, dict):
                skipped_count += 1
                continue

            title = normalize_ai_text(
                raw.get("title")
            )[:200]

            if not title:

                skipped_count += 1
                continue

            if title.casefold() in existing_titles:

                skipped_count += 1
                continue

            priority = normalize_ai_text(
                raw.get("priority"),
                "medium"
            ).lower()

            if priority not in {
                "high",
                "medium",
                "low"
            }:

                priority = "medium"

            description = normalize_ai_text(
                raw.get("description")
            )

            phase = normalize_ai_text(
                raw.get("phase")
            )

            estimated_days = raw.get(
                "estimated_days"
            )

            if phase:

                description += (
                    f"\nPhase: {phase}"
                )

            if estimated_days:

                description += (
                    f"\nEstimated days: "
                    f"{estimated_days}"
                )

            insert_task(
                db=db,
                project_id=project_id,
                title=title,
                category=normalize_ai_text(
                    raw.get("category"),
                    "General"
                )[:100],
                description=description.strip()[:5000],
                assigned_to=normalize_ai_text(
                    raw.get("assigned_role"),
                    ""
                )[:200],
                priority=priority,
                status="pending"
            )

            existing_titles.add(
                title.casefold()
            )

            imported_count += 1

        if imported_count == 0 and not existing_tasks:

            raise HTTPException(
                422,
                "No valid tasks could be imported."
            )

        db.execute(
            """
            INSERT INTO production_task_imports (
                project_id,
                plan_version
            )
            VALUES (?, ?)
            """,
            (
                project_id,
                version
            )
        )

        return {
            "message": "AI task import completed.",
            "imported_count": imported_count,
            "skipped_count": skipped_count,
            "source_plan_version": version,
            **build_task_response(
                db,
                project_id
            )
        }


@router.get(
    "/{project_id}/producer/tasks/{task_id}"
)
def get_single_task(
    project_id: str,
    task_id: str
):

    with get_db() as db:

        return fetch_task(
            db,
            project_id,
            task_id
        )


@router.patch(
    "/{project_id}/producer/tasks/{task_id}"
)
def update_task(
    project_id: str,
    task_id: str,
    request: UpdateTaskRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db,
            project_id
        )

        fetch_task(
            db,
            project_id,
            task_id
        )

        changes = request.model_dump(
            exclude_unset=True
        )

        allowed_fields = {
            "title",
            "category",
            "description",
            "assigned_to",
            "due_date",
            "priority",
            "status"
        }

        updates = []
        values = []

        for field, value in changes.items():

            if field not in allowed_fields:
                continue

            if value is None and field != "due_date":

                raise HTTPException(
                    422,
                    f"{field} cannot be null."
                )

            if field == "title":

                value = value.strip()

                if not value:

                    raise HTTPException(
                        422,
                        "Task title cannot be empty."
                    )

            if isinstance(value, date):

                value = value.isoformat()

            updates.append(
                f"{field} = ?"
            )

            values.append(value)

        if updates:

            values.extend([
                project_id,
                task_id
            ])

            db.execute(
                f"""
                UPDATE production_tasks
                SET {", ".join(updates)}
                WHERE project_id = ?
                AND id = ?
                """,
                values
            )

        return {
            "message": "Task updated successfully.",
            "task": fetch_task(
                db,
                project_id,
                task_id
            ),
            **build_task_response(
                db,
                project_id
            )
        }


@router.patch(
    "/{project_id}/producer/tasks/{task_id}/status"
)
def update_task_status(
    project_id: str,
    task_id: str,
    request: TaskStatusRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db,
            project_id
        )

        fetch_task(
            db,
            project_id,
            task_id
        )

        db.execute(
            """
            UPDATE production_tasks
            SET status = ?
            WHERE project_id = ?
            AND id = ?
            """,
            (
                request.status,
                project_id,
                task_id
            )
        )

        return {
            "message": "Task status updated.",
            "task": fetch_task(
                db,
                project_id,
                task_id
            ),
            **build_task_response(
                db,
                project_id
            )
        }


@router.delete(
    "/{project_id}/producer/tasks/{task_id}"
)
def delete_task(
    project_id: str,
    task_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db,
            project_id
        )

        fetch_task(
            db,
            project_id,
            task_id
        )

        db.execute(
            """
            DELETE FROM production_tasks
            WHERE project_id = ?
            AND id = ?
            """,
            (
                project_id,
                task_id
            )
        )

        return {
            "message": "Task deleted successfully.",
            **build_task_response(
                db,
                project_id
            )
        }
