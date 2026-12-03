
import uuid

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.database import get_db
from producing.storage import read_producer_context


router = APIRouter(
    prefix="/api/projects",
    tags=["Production Payments"]
)


class CreatePaymentRequest(BaseModel):

    recipient: str = Field(
        min_length=1,
        max_length=200
    )

    category: str = Field(
        min_length=1,
        max_length=100
    )

    description: str = Field(
        default="",
        max_length=5000
    )

    total_amount: Decimal = Field(
        ge=0,
        le=100000000000,
        decimal_places=2
    )

    advance_amount: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=100000000000,
        decimal_places=2
    )

    due_date: Optional[date] = None


class UpdatePaymentRequest(BaseModel):

    recipient: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=200
    )

    category: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    description: Optional[str] = Field(
        default=None,
        max_length=5000
    )

    total_amount: Optional[Decimal] = Field(
        default=None,
        ge=0,
        le=100000000000,
        decimal_places=2
    )

    due_date: Optional[date] = None


class RecordPaymentRequest(BaseModel):

    amount: Decimal = Field(
        gt=0,
        le=100000000000,
        decimal_places=2
    )

    payment_date: date = Field(
        default_factory=date.today
    )

    payment_method: str = Field(
        default="UPI",
        max_length=100
    )

    reference: str = Field(
        default="",
        max_length=200
    )

    notes: str = Field(
        default="",
        max_length=2000
    )


def to_paise(amount):

    return int(
        (Decimal(str(amount)) * 100).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )
    )


def to_rupees(amount):

    return amount / 100


def init_production_payments():

    with get_db() as db:

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            payment_transactions (
                id TEXT PRIMARY KEY,
                payment_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                amount_paise INTEGER NOT NULL,
                payment_date TEXT NOT NULL,
                payment_method TEXT DEFAULT '',
                reference TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                CHECK(amount_paise > 0),

                FOREIGN KEY(payment_id)
                    REFERENCES payments(id)
                    ON DELETE CASCADE,

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_payment_transactions
            ON payment_transactions(payment_id)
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


def format_payment(record):

    payment = dict(record)

    total = payment["total_amount_paise"]
    paid = payment["paid_amount_paise"]
    balance = total - paid

    if balance == 0:

        status = "paid"

    elif paid == 0:

        status = "unpaid"

    else:

        status = "partial"

    due_date = payment.get("due_date")

    overdue = bool(
        due_date
        and due_date < date.today().isoformat()
        and balance > 0
    )

    payment.update({
        "total_amount": to_rupees(total),
        "paid_amount": to_rupees(paid),
        "balance_amount_paise": balance,
        "balance_amount": to_rupees(balance),
        "status": status,
        "overdue": overdue
    })

    return payment


def fetch_payment(db, project_id, payment_id):

    record = db.execute(
        """
        SELECT *
        FROM payments
        WHERE project_id = ?
        AND id = ?
        """,
        (project_id, payment_id)
    ).fetchone()

    if not record:

        raise HTTPException(
            404,
            "Payment not found."
        )

    return format_payment(record)


def fetch_payments(db, project_id):

    records = db.execute(
        """
        SELECT *
        FROM payments
        WHERE project_id = ?
        ORDER BY
            CASE
                WHEN due_date IS NULL THEN 1
                ELSE 0
            END,
            due_date ASC,
            created_at DESC
        """,
        (project_id,)
    ).fetchall()

    return [
        format_payment(record)
        for record in records
    ]


def get_payment_statistics(payments):

    committed = sum(
        p["total_amount_paise"]
        for p in payments
    )

    paid = sum(
        p["paid_amount_paise"]
        for p in payments
    )

    outstanding = committed - paid

    return {
        "total_payments": len(payments),

        "paid_count": sum(
            p["status"] == "paid"
            for p in payments
        ),

        "partial_count": sum(
            p["status"] == "partial"
            for p in payments
        ),

        "unpaid_count": sum(
            p["status"] == "unpaid"
            for p in payments
        ),

        "overdue_count": sum(
            p["overdue"]
            for p in payments
        ),

        "committed_amount_paise": committed,
        "paid_amount_paise": paid,
        "outstanding_amount_paise": outstanding,

        "committed_amount": to_rupees(committed),
        "paid_amount": to_rupees(paid),
        "outstanding_amount": to_rupees(outstanding)
    }


def build_payment_response(db, project_id):

    payments = fetch_payments(
        db,
        project_id
    )

    return {
        "project_id": project_id,
        "payments": payments,
        "statistics": get_payment_statistics(
            payments
        )
    }


def insert_transaction(
    db,
    project_id,
    payment_id,
    amount_paise,
    payment_date,
    payment_method="",
    reference="",
    notes=""
):

    transaction_id = str(uuid.uuid4())

    db.execute(
        """
        INSERT INTO payment_transactions (
            id,
            payment_id,
            project_id,
            amount_paise,
            payment_date,
            payment_method,
            reference,
            notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            transaction_id,
            payment_id,
            project_id,
            amount_paise,
            payment_date,
            payment_method,
            reference,
            notes
        )
    )

    return transaction_id


@router.get("/{project_id}/producer/payments")
def get_payments(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        ensure_project_exists(db, project_id)

        return build_payment_response(
            db,
            project_id
        )


@router.post("/{project_id}/producer/payments")
def create_payment(
    project_id: str,
    request: CreatePaymentRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(db, project_id)

        recipient = request.recipient.strip()
        category = request.category.strip()

        if not recipient or not category:

            raise HTTPException(
                422,
                "Recipient and category are required."
            )

        total = to_paise(request.total_amount)
        advance = to_paise(request.advance_amount)

        if advance > total:

            raise HTTPException(
                422,
                "Advance cannot exceed total amount."
            )

        payment_id = str(uuid.uuid4())

        db.execute(
            """
            INSERT INTO payments (
                id,
                project_id,
                recipient,
                category,
                description,
                total_amount_paise,
                paid_amount_paise,
                due_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payment_id,
                project_id,
                recipient,
                category,
                request.description,
                total,
                advance,
                (
                    request.due_date.isoformat()
                    if request.due_date else None
                )
            )
        )

        if advance > 0:

            insert_transaction(
                db,
                project_id,
                payment_id,
                advance,
                date.today().isoformat(),
                payment_method="Unspecified",
                notes="Initial advance payment"
            )

        return {
            "message": "Payment created successfully.",
            "payment": fetch_payment(
                db,
                project_id,
                payment_id
            ),
            **build_payment_response(
                db,
                project_id
            )
        }


@router.get(
    "/{project_id}/producer/payments/{payment_id}"
)
def get_single_payment(
    project_id: str,
    payment_id: str
):

    with get_db() as db:

        return fetch_payment(
            db,
            project_id,
            payment_id
        )


@router.patch(
    "/{project_id}/producer/payments/{payment_id}"
)
def update_payment(
    project_id: str,
    payment_id: str,
    request: UpdatePaymentRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(db, project_id)

        payment = fetch_payment(
            db,
            project_id,
            payment_id
        )

        changes = request.model_dump(
            exclude_unset=True
        )

        updates = []
        values = []

        for field, value in changes.items():

            if value is None and field != "due_date":

                raise HTTPException(
                    422,
                    f"{field} cannot be null."
                )

            if field == "total_amount":

                value = to_paise(value)

                if value < payment["paid_amount_paise"]:

                    raise HTTPException(
                        422,
                        "Total cannot be less than amount paid."
                    )

                field = "total_amount_paise"

            elif field in {"recipient", "category"}:

                value = value.strip()

                if not value:

                    raise HTTPException(
                        422,
                        f"{field} cannot be empty."
                    )

            elif isinstance(value, date):

                value = value.isoformat()

            updates.append(f"{field} = ?")
            values.append(value)

        if updates:

            values.extend([
                project_id,
                payment_id
            ])

            db.execute(
                f"""
                UPDATE payments
                SET {", ".join(updates)}
                WHERE project_id = ?
                AND id = ?
                """,
                values
            )

        return {
            "message": "Payment updated.",
            "payment": fetch_payment(
                db,
                project_id,
                payment_id
            ),
            **build_payment_response(
                db,
                project_id
            )
        }


@router.post(
    "/{project_id}/producer/payments/{payment_id}/record"
)
def record_payment(
    project_id: str,
    payment_id: str,
    request: RecordPaymentRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(db, project_id)

        payment = fetch_payment(
            db,
            project_id,
            payment_id
        )

        amount = to_paise(request.amount)

        if request.payment_date > date.today():

            raise HTTPException(
                422,
                "Payment date cannot be in the future."
            )

        if amount > payment["balance_amount_paise"]:

            raise HTTPException(
                422,
                "Payment exceeds outstanding balance."
            )

        transaction_id = insert_transaction(
            db,
            project_id,
            payment_id,
            amount,
            request.payment_date.isoformat(),
            request.payment_method,
            request.reference,
            request.notes
        )

        db.execute(
            """
            UPDATE payments
            SET paid_amount_paise =
                paid_amount_paise + ?
            WHERE project_id = ?
            AND id = ?
            """,
            (
                amount,
                project_id,
                payment_id
            )
        )

        return {
            "message": "Payment recorded successfully.",
            "transaction_id": transaction_id,
            "payment": fetch_payment(
                db,
                project_id,
                payment_id
            ),
            **build_payment_response(
                db,
                project_id
            )
        }


@router.get(
    "/{project_id}/producer/payments/{payment_id}/history"
)
def payment_history(
    project_id: str,
    payment_id: str
):

    with get_db() as db:

        db.execute("BEGIN")

        payment = fetch_payment(
            db,
            project_id,
            payment_id
        )

        records = db.execute(
            """
            SELECT *
            FROM payment_transactions
            WHERE project_id = ?
            AND payment_id = ?
            ORDER BY
                payment_date DESC,
                created_at DESC
            """,
            (
                project_id,
                payment_id
            )
        ).fetchall()

        transactions = []

        for record in records:

            item = dict(record)

            item["amount"] = to_rupees(
                item["amount_paise"]
            )

            transactions.append(item)

        recorded_total = sum(
            item["amount_paise"]
            for item in transactions
        )

        return {
            "payment": payment,
            "transactions": transactions,
            "unitemized_paid_amount": to_rupees(
                payment["paid_amount_paise"]
                - recorded_total
            )
        }


@router.delete(
    "/{project_id}/producer/payments/{payment_id}"
)
def delete_payment(
    project_id: str,
    payment_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        read_producer_context(db, project_id)

        payment = fetch_payment(
            db,
            project_id,
            payment_id
        )

        if payment["paid_amount_paise"] > 0:

            raise HTTPException(
                409,
                "Cannot delete a payment with recorded transactions."
            )

        db.execute(
            """
            DELETE FROM payments
            WHERE project_id = ?
            AND id = ?
            """,
            (
                project_id,
                payment_id
            )
        )

        return {
            "message": "Payment deleted.",
            **build_payment_response(
                db,
                project_id
            )
        }
