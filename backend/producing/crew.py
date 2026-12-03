
import uuid
import json

from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.database import get_db
from producing.storage import read_producer_context
from producing.payments import to_paise, to_rupees


router = APIRouter(
    prefix="/api/projects",
    tags=["Cast and Crew"]
)


MemberType = Literal[
    "cast",
    "crew"
]

MemberStatus = Literal[
    "pending",
    "contacted",
    "confirmed",
    "declined",
    "completed"
]


class MemberRequest(BaseModel):

    name: str = Field(
        min_length=1,
        max_length=200
    )

    role: str = Field(
        min_length=1,
        max_length=200
    )

    member_type: MemberType = "crew"

    department: str = Field(
        default="General",
        max_length=100
    )

    character_name: str = Field(
        default="",
        max_length=200
    )

    email: str = Field(
        default="",
        max_length=254
    )

    phone: str = Field(
        default="",
        max_length=50
    )

    remuneration: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=100000000000,
        decimal_places=2
    )

    status: MemberStatus = "pending"

    notes: str = Field(
        default="",
        max_length=5000
    )


def init_production_crew():

    with get_db() as db:

        columns = {
            row["name"]
            for row in db.execute(
                "PRAGMA table_info(crew_members)"
            ).fetchall()
        }

        migrations = {
            "member_type":
                "TEXT NOT NULL DEFAULT 'crew'",

            "department":
                "TEXT NOT NULL DEFAULT 'General'",

            "remuneration_paise":
                "INTEGER NOT NULL DEFAULT 0",

            "status":
                "TEXT NOT NULL DEFAULT 'pending'",

            "payment_id":
                "TEXT"
        }

        for column, definition in migrations.items():

            if column not in columns:

                db.execute(
                    f"""
                    ALTER TABLE crew_members
                    ADD COLUMN {column} {definition}
                    """
                )

        db.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_crew_project_type
            ON crew_members(
                project_id,
                member_type
            )
            """
        )


def ensure_project_exists(db, project_id):

    project = db.execute(
        "SELECT id FROM projects WHERE id = ?",
        (project_id,)
    ).fetchone()

    if not project:

        raise HTTPException(
            404,
            "Production not found."
        )


def format_member(db, record):

    member = dict(record)

    member["remuneration"] = to_rupees(
        member["remuneration_paise"]
    )

    member["paid_amount"] = 0
    member["outstanding_amount"] = member[
        "remuneration"
    ]

    member["payment_linked"] = False

    if member.get("payment_id"):

        payment = db.execute(
            """
            SELECT *
            FROM payments
            WHERE id = ?
            AND project_id = ?
            """,
            (
                member["payment_id"],
                member["project_id"]
            )
        ).fetchone()

        if payment:

            member["payment_linked"] = True

            member["paid_amount"] = to_rupees(
                payment["paid_amount_paise"]
            )

            member["outstanding_amount"] = to_rupees(
                payment["total_amount_paise"]
                - payment["paid_amount_paise"]
            )

            member["payment_total"] = to_rupees(
                payment["total_amount_paise"]
            )

            member["payment_amount_mismatch"] = (
                payment["total_amount_paise"]
                != member["remuneration_paise"]
            )

    return member


def fetch_member(db, project_id, member_id):

    record = db.execute(
        """
        SELECT *
        FROM crew_members
        WHERE project_id = ?
        AND id = ?
        """,
        (project_id, member_id)
    ).fetchone()

    if not record:

        raise HTTPException(
            404,
            "Cast or crew member not found."
        )

    return format_member(db, record)


def fetch_members(db, project_id):

    records = db.execute(
        """
        SELECT *
        FROM crew_members
        WHERE project_id = ?
        ORDER BY
            member_type,
            department,
            name
        """,
        (project_id,)
    ).fetchall()

    return [
        format_member(db, record)
        for record in records
    ]


def build_crew_response(db, project_id):

    members = fetch_members(
        db,
        project_id
    )

    return {
        "project_id": project_id,
        "members": members,

        "statistics": {
            "total_members": len(members),

            "cast_count": sum(
                m["member_type"] == "cast"
                for m in members
            ),

            "crew_count": sum(
                m["member_type"] == "crew"
                for m in members
            ),

            "confirmed_count": sum(
                m["status"] == "confirmed"
                for m in members
            ),

            "pending_count": sum(
                m["status"] in {
                    "pending", "contacted"
                }
                for m in members
            ),

            "total_remuneration": to_rupees(
                sum(
                    m["remuneration_paise"]
                    for m in members
                    if m["status"] != "declined"
                )
            ),

            "total_paid": round(
                sum(
                    m["paid_amount"]
                    for m in members
                ),
                2
            )
        }
    }


@router.get("/{project_id}/producer/crew")
def get_crew(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        ensure_project_exists(
            db, project_id
        )

        return build_crew_response(
            db, project_id
        )


@router.post("/{project_id}/producer/crew")
def create_member(
    project_id: str,
    request: MemberRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        name = request.name.strip()
        role = request.role.strip()

        if not name or not role:

            raise HTTPException(
                422,
                "Name and role are required."
            )

        member_id = str(uuid.uuid4())

        db.execute(
            """
            INSERT INTO crew_members (
                id,
                project_id,
                name,
                role,
                member_type,
                department,
                character_name,
                email,
                phone,
                remuneration_paise,
                status,
                notes
            )
            VALUES (
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?
            )
            """,
            (
                member_id,
                project_id,
                name,
                role,
                request.member_type,
                request.department,
                request.character_name,
                request.email,
                request.phone,
                to_paise(request.remuneration),
                request.status,
                request.notes
            )
        )

        return {
            "message": "Member added successfully.",

            "member": fetch_member(
                db,
                project_id,
                member_id
            ),

            **build_crew_response(
                db, project_id
            )
        }


@router.get(
    "/{project_id}/producer/crew/requirements"
)
def get_crew_requirements(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        context = read_producer_context(
            db, project_id
        )

        state = context["department"]

        if state["status"] not in {
            "review", "approved"
        }:

            raise HTTPException(
                409,
                "Generate a current production plan first."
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
                state["current_version"]
            )
        ).fetchone()

        if not record:

            raise HTTPException(
                409,
                "Production plan not generated."
            )

        result = json.loads(record["content"])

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

        plan = result.get("plan") or {}

        return {
            "source_plan_version":
                state["current_version"],

            "cast_requirements":
                plan.get("cast", []),

            "crew_requirements":
                plan.get("crew", [])
        }


@router.get(
    "/{project_id}/producer/crew/{member_id}"
)
def get_member(
    project_id: str,
    member_id: str
):

    with get_db() as db:

        return fetch_member(
            db,
            project_id,
            member_id
        )


@router.put(
    "/{project_id}/producer/crew/{member_id}"
)
def update_member(
    project_id: str,
    member_id: str,
    request: MemberRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        member = fetch_member(
            db,
            project_id,
            member_id
        )

        name = request.name.strip()
        role = request.role.strip()

        if not name or not role:

            raise HTTPException(
                422,
                "Name and role are required."
            )

        remuneration = to_paise(
            request.remuneration
        )

        if member["payment_linked"]:

            if (
                remuneration
                != member["remuneration_paise"]
                or name != member["name"]
                or request.member_type
                != member["member_type"]
            ):

                raise HTTPException(
                    409,
                    "Unlink the payment before changing "
                    "name, member type or remuneration."
                )

        db.execute(
            """
            UPDATE crew_members
            SET name = ?,
                role = ?,
                member_type = ?,
                department = ?,
                character_name = ?,
                email = ?,
                phone = ?,
                remuneration_paise = ?,
                status = ?,
                notes = ?
            WHERE project_id = ?
            AND id = ?
            """,
            (
                name,
                role,
                request.member_type,
                request.department,
                request.character_name,
                request.email,
                request.phone,
                remuneration,
                request.status,
                request.notes,
                project_id,
                member_id
            )
        )

        return {
            "message": "Member updated.",

            "member": fetch_member(
                db,
                project_id,
                member_id
            ),

            **build_crew_response(
                db, project_id
            )
        }


@router.post(
    "/{project_id}/producer/crew/{member_id}/payment"
)
def create_member_payment(
    project_id: str,
    member_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        member = fetch_member(
            db,
            project_id,
            member_id
        )

        if member["payment_linked"]:

            return {
                "message": "Payment already linked.",
                "member": member
            }

        if member["status"] != "confirmed":

            raise HTTPException(
                409,
                "Confirm the member before creating a payment."
            )

        if member["remuneration_paise"] <= 0:

            raise HTTPException(
                422,
                "Set remuneration first."
            )

        payment_id = str(uuid.uuid4())

        category = (
            "cast"
            if member["member_type"] == "cast"
            else "crew"
        )

        db.execute(
            """
            INSERT INTO payments (
                id,
                project_id,
                recipient,
                category,
                description,
                total_amount_paise,
                paid_amount_paise
            )
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (
                payment_id,
                project_id,
                member["name"],
                category,
                f"Remuneration: {member['role']}",
                member["remuneration_paise"]
            )
        )

        db.execute(
            """
            UPDATE crew_members
            SET payment_id = ?
            WHERE project_id = ?
            AND id = ?
            """,
            (
                payment_id,
                project_id,
                member_id
            )
        )

        return {
            "message": "Remuneration payment created.",
            "payment_id": payment_id,

            "member": fetch_member(
                db,
                project_id,
                member_id
            )
        }


@router.delete(
    "/{project_id}/producer/crew/{member_id}/payment"
)
def unlink_member_payment(
    project_id: str,
    member_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        fetch_member(
            db,
            project_id,
            member_id
        )

        db.execute(
            """
            UPDATE crew_members
            SET payment_id = NULL
            WHERE project_id = ?
            AND id = ?
            """,
            (project_id, member_id)
        )

        return {
            "message": (
                "Payment unlinked. "
                "Financial record preserved."
            )
        }


@router.delete(
    "/{project_id}/producer/crew/{member_id}"
)
def delete_member(
    project_id: str,
    member_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        member = fetch_member(
            db,
            project_id,
            member_id
        )

        if member["payment_linked"]:

            raise HTTPException(
                409,
                "Unlink the payment before deleting the member."
            )

        db.execute(
            """
            DELETE FROM crew_members
            WHERE project_id = ?
            AND id = ?
            """,
            (project_id, member_id)
        )

        return {
            "message": "Member removed.",

            **build_crew_response(
                db, project_id
            )
        }
