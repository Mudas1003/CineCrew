from fastapi import HTTPException


DEPARTMENTS = [
    "screenwriter",
    "director",
    "cinematographer",
    "producer"
]


DEPARTMENT_NAMES = {
    "screenwriter": "Writers' Room",
    "director": "Director's Desk",
    "cinematographer": "Cinematography",
    "producer": "Producer's Office"
}


def get_next_department(department):

    if department not in DEPARTMENTS:

        raise HTTPException(
            status_code=400,
            detail="Invalid department."
        )

    index = DEPARTMENTS.index(department)

    if index == len(DEPARTMENTS) - 1:

        return "documentation"

    return DEPARTMENTS[index + 1]


def get_previous_departments(department):

    if department not in DEPARTMENTS:

        raise HTTPException(
            status_code=400,
            detail="Invalid department."
        )

    index = DEPARTMENTS.index(department)

    return DEPARTMENTS[:index]


def ensure_department_unlocked(db, project_id, department):

    previous_departments = get_previous_departments(
        department
    )

    for previous in previous_departments:

        record = db.execute(
            """
            SELECT status
            FROM department_states
            WHERE project_id = ?
            AND department = ?
            """,
            (project_id, previous)
        ).fetchone()

        if not record or record["status"] != "approved":

            raise HTTPException(
                status_code=409,
                detail=(
                    f"{DEPARTMENT_NAMES[previous]} "
                    "must be approved first."
                )
            )


def invalidate_downstream(db, project_id, department):

    index = DEPARTMENTS.index(department)

    downstream = DEPARTMENTS[index + 1:]

    for name in downstream:

        db.execute(
            """
            UPDATE department_states
            SET status = CASE
                WHEN current_version > 0 THEN 'needs_review'
                ELSE 'pending'
            END,
            approved_version = NULL,
            approved_at = NULL
            WHERE project_id = ?
            AND department = ?
            """,
            (project_id, name)
        )

    db.execute(
        """
        UPDATE documents
        SET status = 'needs_review',
            updated_at = CURRENT_TIMESTAMP
        WHERE project_id = ?
        AND document_type IN (
            'screenplay',
            'director_treatment',
            'shot_list',
            'storyboard',
            'budget',
            'schedule',
            'call_sheet'
        )
        """,
        (project_id,)
    )