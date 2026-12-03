
import uuid

from datetime import date
from decimal import Decimal
from typing import Literal, Optional, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.database import get_db
from producing.storage import read_producer_context
from producing.payments import to_paise, to_rupees

import json


router = APIRouter(
    prefix="/api/projects",
    tags=["Production Bookings"]
)


BookingType = Literal[
    "location",
    "camera_equipment",
    "lighting_equipment",
    "sound_equipment",
    "studio",
    "transport",
    "accommodation",
    "catering",
    "props",
    "costumes",
    "other"
]


BookingStatus = Literal[
    "pending",
    "requested",
    "confirmed",
    "completed",
    "cancelled"
]


PermissionStatus = Literal[
    "not_required",
    "pending",
    "requested",
    "approved",
    "rejected"
]


CATEGORY_MAP = {
    "location": "locations",
    "camera_equipment": "camera_equipment",
    "lighting_equipment": "lighting_equipment",
    "sound_equipment": "sound_equipment",
    "studio": "locations",
    "transport": "transport",
    "accommodation": "accommodation",
    "catering": "food_and_catering",
    "props": "art_and_props",
    "costumes": "costumes_and_makeup",
    "other": "other"
}


class BookingRequest(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=200
    )

    booking_type: BookingType

    vendor: str = Field(
        default="",
        max_length=200
    )

    contact_person: str = Field(
        default="",
        max_length=200
    )

    phone: str = Field(
        default="",
        max_length=50
    )

    email: str = Field(
        default="",
        max_length=254
    )

    address: str = Field(
        default="",
        max_length=1000
    )

    start_date: Optional[date] = None

    end_date: Optional[date] = None

    quantity: int = Field(
        default=1,
        ge=1,
        le=100000
    )

    estimated_cost: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=100000000000,
        decimal_places=2
    )

    status: BookingStatus = "pending"

    permission_status: PermissionStatus = "pending"

    scene_numbers: List[int] = Field(
        default_factory=list
    )

    notes: str = Field(
        default="",
        max_length=5000
    )


def init_production_bookings():

    with get_db() as db:

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_bookings (

                id TEXT PRIMARY KEY,

                project_id TEXT NOT NULL,

                title TEXT NOT NULL,

                booking_type TEXT NOT NULL,

                vendor TEXT DEFAULT '',

                contact_person TEXT DEFAULT '',

                phone TEXT DEFAULT '',

                email TEXT DEFAULT '',

                address TEXT DEFAULT '',

                start_date TEXT,

                end_date TEXT,

                quantity INTEGER DEFAULT 1,

                estimated_cost_paise
                    INTEGER NOT NULL DEFAULT 0,

                status TEXT DEFAULT 'pending',

                permission_status
                    TEXT DEFAULT 'pending',

                scene_numbers TEXT DEFAULT '[]',

                payment_id TEXT,

                notes TEXT DEFAULT '',

                created_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                updated_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                CHECK(quantity > 0),

                CHECK(estimated_cost_paise >= 0),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE,

                FOREIGN KEY(payment_id)
                    REFERENCES payments(id)
                    ON DELETE SET NULL
            )
            """
        )

        db.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_bookings_project
            ON production_bookings(
                project_id,
                booking_type,
                status
            )
            """
        )


def ensure_project_exists(db, project_id):

    record = db.execute(
        "SELECT id FROM projects WHERE id = ?",
        (project_id,)
    ).fetchone()

    if not record:

        raise HTTPException(
            404,
            "Production not found."
        )


def validate_booking(request, context):

    if not request.title.strip():

        raise HTTPException(
            422,
            "Booking title cannot be empty."
        )

    if (
        request.start_date
        and request.end_date
        and request.end_date < request.start_date
    ):

        raise HTTPException(
            422,
            "End date cannot be before start date."
        )

    valid_scenes = {
        scene["scene_number"]
        for scene in context["screenplay"]["scenes"]
    }

    invalid_scenes = (
        set(request.scene_numbers)
        - valid_scenes
    )

    if invalid_scenes:

        raise HTTPException(
            422,
            f"Invalid scene numbers: {sorted(invalid_scenes)}"
        )


def format_booking(db, record):

    booking = dict(record)

    booking["scene_numbers"] = json.loads(
        booking["scene_numbers"]
    )

    booking["estimated_cost"] = to_rupees(
        booking["estimated_cost_paise"]
    )

    booking["paid_amount"] = 0

    booking["outstanding_amount"] = booking[
        "estimated_cost"
    ]

    booking["payment_linked"] = False

    if booking.get("payment_id"):

        payment = db.execute(
            """
            SELECT *
            FROM payments
            WHERE project_id = ?
            AND id = ?
            """,
            (
                booking["project_id"],
                booking["payment_id"]
            )
        ).fetchone()

        if payment:

            booking["payment_linked"] = True

            booking["paid_amount"] = to_rupees(
                payment["paid_amount_paise"]
            )

            booking["outstanding_amount"] = to_rupees(
                payment["total_amount_paise"]
                - payment["paid_amount_paise"]
            )

            booking["payment_total"] = to_rupees(
                payment["total_amount_paise"]
            )

            booking["payment_amount_mismatch"] = (
                payment["total_amount_paise"]
                != booking["estimated_cost_paise"]
            )

    return booking


def fetch_booking(db, project_id, booking_id):

    record = db.execute(
        """
        SELECT *
        FROM production_bookings
        WHERE project_id = ?
        AND id = ?
        """,
        (project_id, booking_id)
    ).fetchone()

    if not record:

        raise HTTPException(
            404,
            "Booking not found."
        )

    return format_booking(db, record)


def fetch_bookings(db, project_id):

    records = db.execute(
        """
        SELECT *
        FROM production_bookings
        WHERE project_id = ?
        ORDER BY
            CASE
                WHEN start_date IS NULL THEN 1
                ELSE 0
            END,
            start_date,
            created_at DESC
        """,
        (project_id,)
    ).fetchall()

    return [
        format_booking(db, record)
        for record in records
    ]


def build_booking_response(db, project_id):

    bookings = fetch_bookings(
        db, project_id
    )

    active = [
        booking
        for booking in bookings
        if booking["status"] != "cancelled"
    ]

    return {
        "project_id": project_id,

        "bookings": bookings,

        "statistics": {

            "total_bookings": len(bookings),

            "confirmed_count": sum(
                b["status"] == "confirmed"
                for b in bookings
            ),

            "pending_count": sum(
                b["status"] in {
                    "pending", "requested"
                }
                for b in bookings
            ),

            "completed_count": sum(
                b["status"] == "completed"
                for b in bookings
            ),

            "cancelled_count": sum(
                b["status"] == "cancelled"
                for b in bookings
            ),

            "pending_permissions": sum(
                b["permission_status"] in {
                    "pending", "requested"
                }
                for b in active
            ),

            "total_estimated_cost": to_rupees(
                sum(
                    b["estimated_cost_paise"]
                    for b in active
                )
            ),

            "total_paid": round(
                sum(
                    b["paid_amount"]
                    for b in bookings
                ),
                2
            )
        }
    }


@router.get("/{project_id}/producer/bookings")
def get_bookings(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        ensure_project_exists(
            db, project_id
        )

        return build_booking_response(
            db, project_id
        )


@router.post("/{project_id}/producer/bookings")
def create_booking(
    project_id: str,
    request: BookingRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        validate_booking(request, context)

        booking_id = str(uuid.uuid4())

        db.execute(
            """
            INSERT INTO production_bookings (
                id,
                project_id,
                title,
                booking_type,
                vendor,
                contact_person,
                phone,
                email,
                address,
                start_date,
                end_date,
                quantity,
                estimated_cost_paise,
                status,
                permission_status,
                scene_numbers,
                notes
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                booking_id,
                project_id,
                request.title.strip(),
                request.booking_type,
                request.vendor,
                request.contact_person,
                request.phone,
                request.email,
                request.address,

                request.start_date.isoformat()
                if request.start_date else None,

                request.end_date.isoformat()
                if request.end_date else None,

                request.quantity,

                to_paise(request.estimated_cost),

                request.status,
                request.permission_status,

                json.dumps(
                    sorted(set(request.scene_numbers))
                ),

                request.notes
            )
        )

        return {
            "message": "Booking created.",

            "booking": fetch_booking(
                db,
                project_id,
                booking_id
            ),

            **build_booking_response(
                db, project_id
            )
        }


@router.get(
    "/{project_id}/producer/bookings/{booking_id}"
)
def get_booking(
    project_id: str,
    booking_id: str
):

    with get_db() as db:

        return fetch_booking(
            db,
            project_id,
            booking_id
        )


@router.put(
    "/{project_id}/producer/bookings/{booking_id}"
)
def update_booking(
    project_id: str,
    booking_id: str,
    request: BookingRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        validate_booking(request, context)

        booking = fetch_booking(
            db,
            project_id,
            booking_id
        )

        cost = to_paise(
            request.estimated_cost
        )

        if booking["payment_linked"]:

            if (
                cost != booking["estimated_cost_paise"]
                or request.booking_type
                != booking["booking_type"]
                or request.vendor != booking["vendor"]
                or request.title.strip()
                != booking["title"]
            ):

                raise HTTPException(
                    409,
                    "Unlink the payment before changing "
                    "linked financial details."
                )

        db.execute(
            """
            UPDATE production_bookings
            SET title = ?,
                booking_type = ?,
                vendor = ?,
                contact_person = ?,
                phone = ?,
                email = ?,
                address = ?,
                start_date = ?,
                end_date = ?,
                quantity = ?,
                estimated_cost_paise = ?,
                status = ?,
                permission_status = ?,
                scene_numbers = ?,
                notes = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE project_id = ?
            AND id = ?
            """,
            (
                request.title.strip(),
                request.booking_type,
                request.vendor,
                request.contact_person,
                request.phone,
                request.email,
                request.address,

                request.start_date.isoformat()
                if request.start_date else None,

                request.end_date.isoformat()
                if request.end_date else None,

                request.quantity,
                cost,
                request.status,
                request.permission_status,

                json.dumps(
                    sorted(set(request.scene_numbers))
                ),

                request.notes,
                project_id,
                booking_id
            )
        )

        return {
            "message": "Booking updated.",

            "booking": fetch_booking(
                db,
                project_id,
                booking_id
            ),

            **build_booking_response(
                db, project_id
            )
        }


@router.post(
    "/{project_id}/producer/bookings/{booking_id}/payment"
)
def create_booking_payment(
    project_id: str,
    booking_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        booking = fetch_booking(
            db,
            project_id,
            booking_id
        )

        if booking["payment_linked"]:

            return {
                "message": "Payment already linked.",
                "booking": booking
            }

        if booking["status"] != "confirmed":

            raise HTTPException(
                409,
                "Confirm the booking before creating a payment."
            )

        if booking["estimated_cost_paise"] <= 0:

            raise HTTPException(
                422,
                "Set the booking cost first."
            )

        payment_id = str(uuid.uuid4())

        category = CATEGORY_MAP.get(
            booking["booking_type"],
            "other"
        )

        recipient = (
            booking["vendor"]
            or booking["contact_person"]
            or booking["title"]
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
                recipient,
                category,
                f"Booking: {booking['title']}",
                booking["estimated_cost_paise"]
            )
        )

        db.execute(
            """
            UPDATE production_bookings
            SET payment_id = ?
            WHERE project_id = ?
            AND id = ?
            """,
            (
                payment_id,
                project_id,
                booking_id
            )
        )

        return {
            "message": "Booking payment created.",
            "payment_id": payment_id,

            "booking": fetch_booking(
                db,
                project_id,
                booking_id
            )
        }


@router.delete(
    "/{project_id}/producer/bookings/{booking_id}/payment"
)
def unlink_booking_payment(
    project_id: str,
    booking_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        fetch_booking(
            db,
            project_id,
            booking_id
        )

        db.execute(
            """
            UPDATE production_bookings
            SET payment_id = NULL
            WHERE project_id = ?
            AND id = ?
            """,
            (project_id, booking_id)
        )

        return {
            "message": (
                "Payment unlinked. "
                "Financial record preserved."
            )
        }


@router.delete(
    "/{project_id}/producer/bookings/{booking_id}"
)
def delete_booking(
    project_id: str,
    booking_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(
            db, project_id
        )

        booking = fetch_booking(
            db,
            project_id,
            booking_id
        )

        if booking["payment_linked"]:

            raise HTTPException(
                409,
                "Unlink the payment before deleting the booking."
            )

        db.execute(
            """
            DELETE FROM production_bookings
            WHERE project_id = ?
            AND id = ?
            """,
            (project_id, booking_id)
        )

        return {
            "message": "Booking deleted.",

            **build_booking_response(
                db, project_id
            )
        }
