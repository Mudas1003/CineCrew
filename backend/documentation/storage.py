
import json
import uuid

from fastapi import HTTPException

from core.database import get_db
from core.workflow import ensure_department_unlocked


DOCUMENT_TYPES = {
    "screenplay": "Final Screenplay",
    "director_treatment": "Director's Treatment",
    "shot_list": "Technical Shot List",
    "lighting_diagrams": "Lighting Diagrams",
    "production_plan": "Production Plan",
    "budget": "Budget Report",
    "payments": "Payment Report",
    "schedule": "Shooting Schedule",
    "crew_directory": "Cast & Crew Directory",
    "bookings": "Booking Report",
    "storyboard": "Storyboard",
    "agreement": "Legal Agreement",
    "call_sheet": "Call Sheet",
    "custom": "Custom Document",
}


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def init_documentation():

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        columns = {
            row["name"]
            for row in db.execute(
                "PRAGMA table_info(documents)"
            ).fetchall()
        }

        migrations = {
            "source_department": "TEXT",
            "source_version": "INTEGER",
            "source_fingerprint": "TEXT",
            "description": "TEXT DEFAULT ''",
            "origin": "TEXT DEFAULT 'manual'",
        }

        for name, definition in migrations.items():

            if name not in columns:

                db.execute(
                    f"ALTER TABLE documents "
                    f"ADD COLUMN {name} {definition}"
                )

        db.execute("""
            CREATE TABLE IF NOT EXISTS document_versions (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                file_path TEXT,
                source_department TEXT,
                source_version INTEGER,
                source_fingerprint TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                feedback TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                UNIQUE(document_id, version),

                FOREIGN KEY(document_id)
                    REFERENCES documents(id)
                    ON DELETE CASCADE
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_document_versions_document
            ON document_versions(document_id, version)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_documents_type
            ON documents(project_id, document_type)
        """)

        # Preserve existing documents.

        db.execute("""
            INSERT OR IGNORE INTO document_versions (
                id,
                document_id,
                version,
                title,
                content,
                file_path,
                source_department,
                source_version,
                source_fingerprint,
                status
            )
            SELECT
                lower(hex(randomblob(16))),
                id,
                version,
                title,
                COALESCE(content, '{}'),
                file_path,
                source_department,
                source_version,
                source_fingerprint,
                status
            FROM documents
        """)

    print("[DOCUMENTATION] Document system ready.")


# ==========================================
# ACCESS VALIDATION
# ==========================================

def ensure_documentation_unlocked(db, project_id):

    project = db.execute("""
        SELECT *
        FROM projects
        WHERE id = ?
    """, (project_id,)).fetchone()

    if not project:

        raise HTTPException(
            status_code=404,
            detail="Production not found."
        )

    ensure_department_unlocked(
        db,
        project_id,
        "producer"
    )

    producer = db.execute("""
        SELECT status
        FROM department_states
        WHERE project_id = ?
        AND department = 'producer'
    """, (project_id,)).fetchone()

    if not producer or producer["status"] != "approved":

        raise HTTPException(
            status_code=409,
            detail="Producer approval is required."
        )

    return dict(project)


# ==========================================
# DOCUMENT FORMATTING
# ==========================================

def format_document(row):

    document = dict(row)

    try:

        document["content"] = json.loads(
            document.get("content") or "{}"
        )

    except (ValueError, TypeError):

        document["content"] = {
            "text": document.get("content", "")
        }

    document["type_label"] = DOCUMENT_TYPES.get(
        document["document_type"],
        document["document_type"]
    )

    document["has_file"] = bool(
        document.get("file_path")
    )

    # Do not expose internal filesystem paths.

    document.pop("file_path", None)

    return document


# ==========================================
# FETCH DOCUMENT
# ==========================================

def fetch_document(db, project_id, document_id):

    row = db.execute("""
        SELECT *
        FROM documents
        WHERE id = ?
        AND project_id = ?
    """, (
        document_id,
        project_id
    )).fetchone()

    if not row:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    return row


# ==========================================
# LIST DOCUMENTS
# ==========================================

def list_documents(project_id):

    with get_db() as db:

        ensure_documentation_unlocked(
            db,
            project_id
        )

        rows = db.execute("""
            SELECT *
            FROM documents
            WHERE project_id = ?
            ORDER BY updated_at DESC, id
        """, (project_id,)).fetchall()

        documents = [
            format_document(row)
            for row in rows
        ]

        return {
            "project_id": project_id,
            "documents": documents,

            "statistics": {
                "total_documents": len(documents),

                "draft_documents": sum(
                    d["status"] == "draft"
                    for d in documents
                ),

                "approved_documents": sum(
                    d["status"] == "approved"
                    for d in documents
                ),

                "outdated_documents": sum(
                    d["status"] == "needs_review"
                    for d in documents
                ),
            }
        }


# ==========================================
# GET INDIVIDUAL DOCUMENT
# ==========================================

def get_document(project_id, document_id):

    with get_db() as db:

        ensure_documentation_unlocked(
            db,
            project_id
        )

        return format_document(
            fetch_document(
                db,
                project_id,
                document_id
            )
        )


# ==========================================
# SAVE VERSION HISTORY
# ==========================================

def save_version(db, document, feedback=""):

    db.execute("""
        INSERT INTO document_versions (
            id,
            document_id,
            version,
            title,
            content,
            file_path,
            source_department,
            source_version,
            source_fingerprint,
            status,
            feedback
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(uuid.uuid4()),
        document["id"],
        document["version"],
        document["title"],
        document["content"],
        document["file_path"],
        document["source_department"],
        document["source_version"],
        document["source_fingerprint"],
        document["status"],
        feedback
    ))


# ==========================================
# CREATE DOCUMENT
# ==========================================

def create_document(
    project_id,
    document_type,
    title,
    content,
    description=""
):

    if document_type not in DOCUMENT_TYPES:

        raise HTTPException(
            status_code=400,
            detail="Unsupported document type."
        )

    if not title.strip():

        raise HTTPException(
            status_code=400,
            detail="Document title cannot be empty."
        )

    document_id = str(uuid.uuid4())

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        ensure_documentation_unlocked(
            db,
            project_id
        )

        db.execute("""
            INSERT INTO documents (
                id,
                project_id,
                document_type,
                title,
                content,
                description,
                version,
                status,
                origin
            )
            VALUES (
                ?, ?, ?, ?, ?, ?,
                1, 'draft', 'manual'
            )
        """, (
            document_id,
            project_id,
            document_type,
            title.strip(),
            json.dumps(
                content,
                ensure_ascii=False
            ),
            description
        ))

        document = fetch_document(
            db,
            project_id,
            document_id
        )

        save_version(db, document)

        return format_document(document)


# ==========================================
# UPDATE DOCUMENT
# ==========================================

def update_document(
    project_id,
    document_id,
    expected_version,
    title,
    content,
    feedback=""
):

    if not title.strip():

        raise HTTPException(
            status_code=400,
            detail="Document title cannot be empty."
        )

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        ensure_documentation_unlocked(
            db,
            project_id
        )

        current = fetch_document(
            db,
            project_id,
            document_id
        )

        if current["version"] != expected_version:

            raise HTTPException(
                status_code=409,
                detail="Document version has changed."
            )

        if current["origin"] != "manual":

            raise HTTPException(
                status_code=409,
                detail=(
                    "Regenerate this document "
                    "from its source."
                )
            )

        db.execute("""
            UPDATE documents
            SET
                title = ?,
                content = ?,
                version = version + 1,
                status = 'draft',
                file_path = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            AND project_id = ?
        """, (
            title.strip(),
            json.dumps(
                content,
                ensure_ascii=False
            ),
            document_id,
            project_id
        ))

        document = fetch_document(
            db,
            project_id,
            document_id
        )

        save_version(
            db,
            document,
            feedback
        )

        return format_document(document)


# ==========================================
# DOCUMENT VERSION HISTORY
# ==========================================

def get_document_versions(project_id, document_id):

    with get_db() as db:

        ensure_documentation_unlocked(
            db,
            project_id
        )

        fetch_document(
            db,
            project_id,
            document_id
        )

        rows = db.execute("""
            SELECT
                version,
                title,
                status,
                source_department,
                source_version,
                feedback,
                created_at
            FROM document_versions
            WHERE document_id = ?
            ORDER BY version DESC
        """, (document_id,)).fetchall()

        return [
            dict(row)
            for row in rows
        ]
