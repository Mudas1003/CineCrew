
import json

from decimal import Decimal
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.database import get_db
from producing.storage import read_producer_context

from producing.payments import (
    to_paise,
    to_rupees,
    fetch_payments
)

from producing.planner import BUDGET_CATEGORIES


router = APIRouter(
    prefix="/api/projects",
    tags=["Production Budget"]
)


class BudgetAllocation(BaseModel):

    category: str = Field(
        min_length=1,
        max_length=100
    )

    estimated_amount: Decimal = Field(
        ge=0,
        le=100000000000,
        decimal_places=2
    )


class UpdateBudgetRequest(BaseModel):

    allocations: List[BudgetAllocation]


def init_production_budget():

    with get_db() as db:

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_budget_items (
                project_id TEXT NOT NULL,
                category TEXT NOT NULL,
                estimated_amount_paise
                    INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                PRIMARY KEY(
                    project_id,
                    category
                ),

                CHECK(
                    estimated_amount_paise >= 0
                ),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_budget_imports (
                project_id TEXT NOT NULL,
                plan_version INTEGER NOT NULL,
                imported_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                PRIMARY KEY(
                    project_id,
                    plan_version
                ),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
            """
        )


def normalize_category(category):

    return (
        str(category)
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )


def get_project(db, project_id):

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
            404,
            "Production not found."
        )

    return dict(project)


def build_budget_response(db, project_id):

    project = get_project(db, project_id)

    total_budget = to_paise(
        project["budget"]
    )

    records = db.execute(
        """
        SELECT *
        FROM production_budget_items
        WHERE project_id = ?
        """,
        (project_id,)
    ).fetchall()

    allocations = {
        record["category"]:
            record["estimated_amount_paise"]
        for record in records
    }

    payments = fetch_payments(
        db,
        project_id
    )

    categories = list(BUDGET_CATEGORIES)

    for category in allocations:

        if category not in categories:
            categories.append(category)

    for payment in payments:

        category = normalize_category(
            payment["category"]
        )

        if category not in categories:
            categories.append(category)

    items = []

    for category in categories:

        estimated = allocations.get(
            category, 0
        )

        matching = [
            payment
            for payment in payments
            if normalize_category(
                payment["category"]
            ) == category
        ]

        committed = sum(
            payment["total_amount_paise"]
            for payment in matching
        )

        actual = sum(
            payment["paid_amount_paise"]
            for payment in matching
        )

        outstanding = committed - actual

        items.append({
            "category": category,

            "label": category.replace(
                "_", " "
            ).title(),

            "estimated_amount_paise": estimated,
            "committed_amount_paise": committed,
            "actual_amount_paise": actual,
            "outstanding_amount_paise": outstanding,

            "estimated_amount": to_rupees(estimated),
            "committed_amount": to_rupees(committed),
            "actual_amount": to_rupees(actual),
            "outstanding_amount": to_rupees(outstanding),

            "remaining_allocation": to_rupees(
                estimated - actual
            ),

            "uncommitted_allocation": to_rupees(
                estimated - committed
            ),

            "over_budget": committed > estimated
        })

    total_allocated = sum(
        item["estimated_amount_paise"]
        for item in items
    )

    total_committed = sum(
        item["committed_amount_paise"]
        for item in items
    )

    total_actual = sum(
        item["actual_amount_paise"]
        for item in items
    )

    total_outstanding = (
        total_committed - total_actual
    )

    utilization = (
        round(total_actual / total_budget * 100, 2)
        if total_budget > 0 else None
    )

    return {
        "project_id": project_id,
        "currency": "INR",

        "total_budget": to_rupees(total_budget),

        "total_allocated": to_rupees(
            total_allocated
        ),

        "total_committed": to_rupees(
            total_committed
        ),

        "total_actual": to_rupees(
            total_actual
        ),

        "total_outstanding": to_rupees(
            total_outstanding
        ),

        "remaining_budget": to_rupees(
            total_budget - total_actual
        ),

        "uncommitted_budget": to_rupees(
            total_budget - total_committed
        ),

        "unallocated_budget": to_rupees(
            total_budget - total_allocated
        ),

        "utilization_percentage": utilization,

        "over_budget": (
            total_committed > total_budget
        ),

        "allocation_over_budget": (
            total_allocated > total_budget
        ),

        "items": items
    }


def save_budget_items(
    db,
    project_id,
    allocations
):

    for category, amount in allocations.items():

        db.execute(
            """
            INSERT INTO production_budget_items (
                project_id,
                category,
                estimated_amount_paise
            )
            VALUES (?, ?, ?)

            ON CONFLICT(project_id, category)
            DO UPDATE SET
                estimated_amount_paise =
                    excluded.estimated_amount_paise,

                updated_at = CURRENT_TIMESTAMP
            """,
            (
                project_id,
                category,
                amount
            )
        )


@router.get("/{project_id}/producer/budget")
def get_budget(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        return build_budget_response(
            db,
            project_id
        )


@router.post(
    "/{project_id}/producer/budget/import"
)
def import_ai_budget(project_id: str):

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
                "No production plan found."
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
            FROM production_budget_imports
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
                "message": "Budget already imported.",
                **build_budget_response(
                    db,
                    project_id
                )
            }

        existing = db.execute(
            """
            SELECT COUNT(*) AS total
            FROM production_budget_items
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

        if existing["total"] > 0:

            raise HTTPException(
                409,
                "A live budget already exists. "
                "Edit allocations manually to preserve your changes."
            )

        plan = result.get("plan") or {}
        budget = plan.get("budget") or {}
        items = budget.get("items", [])

        if not isinstance(items, list) or not items:

            raise HTTPException(
                409,
                "No AI budget allocation found."
            )

        allocations = {}

        for item in items:

            if not isinstance(item, dict):

                raise HTTPException(
                    422,
                    "Invalid AI budget item."
                )

            category = normalize_category(
                item.get("category", "")
            )

            if not category:

                raise HTTPException(
                    422,
                    "Budget category is missing."
                )

            if category in allocations:

                raise HTTPException(
                    422,
                    "Duplicate budget category."
                )

            amount = item.get(
                "estimated_amount_paise"
            )

            if (
                not isinstance(amount, int)
                or isinstance(amount, bool)
                or amount < 0
            ):

                raise HTTPException(
                    422,
                    "Invalid budget amount."
                )

            allocations[category] = amount

        total_budget = to_paise(
            context["project"]["budget"]
        )

        if sum(allocations.values()) > total_budget:

            raise HTTPException(
                422,
                "AI allocation exceeds production budget."
            )

        save_budget_items(
            db,
            project_id,
            allocations
        )

        db.execute(
            """
            INSERT INTO production_budget_imports (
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
            "message": "AI budget imported successfully.",
            "source_plan_version": version,
            **build_budget_response(
                db,
                project_id
            )
        }


@router.put(
    "/{project_id}/producer/budget/allocations"
)
def update_budget(
    project_id: str,
    request: UpdateBudgetRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db,
            project_id
        )

        existing = db.execute(
            """
            SELECT category, estimated_amount_paise
            FROM production_budget_items
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchall()

        allocations = {
            item["category"]:
                item["estimated_amount_paise"]
            for item in existing
        }

        supplied_categories = set()

        for item in request.allocations:

            category = normalize_category(
                item.category
            )

            if not category:

                raise HTTPException(
                    422,
                    "Category cannot be empty."
                )

            if category in supplied_categories:

                raise HTTPException(
                    422,
                    "Duplicate budget category."
                )

            supplied_categories.add(category)

            allocations[category] = to_paise(
                item.estimated_amount
            )

        total_budget = to_paise(
            context["project"]["budget"]
        )

        if sum(allocations.values()) > total_budget:

            raise HTTPException(
                422,
                "Total allocation exceeds production budget."
            )

        save_budget_items(
            db,
            project_id,
            allocations
        )

        return {
            "message": "Budget allocations updated.",
            **build_budget_response(
                db,
                project_id
            )
        }
