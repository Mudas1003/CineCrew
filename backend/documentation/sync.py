
import hashlib
import json
import uuid

from fastapi import HTTPException

from core.database import get_db

from documentation.storage import (
    ensure_documentation_unlocked,
    fetch_document,
    format_document,
    save_version,
)


CREATIVE_DOCUMENTS = [
    {
        "department": "screenwriter",
        "document_type": "screenplay",
        "title": "Final Screenplay",
    },
    {
        "department": "director",
        "document_type": "director_treatment",
        "title": "Director's Treatment",
    },
    {
        "department": "cinematographer",
        "document_type": "shot_list",
        "title": "Technical Shot List",
    },
    {
        "department": "cinematographer",
        "document_type": "lighting_diagrams",
        "title": "Lighting Plan",
    },
    {
        "department": "producer",
        "document_type": "production_plan",
        "title": "Production Plan",
    },
]


def fingerprint(content):

    serialized = json.dumps(
        content,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def read_approved_department(
    db,
    project_id,
    department
):

    row = db.execute("""
        SELECT
            v.version,
            v.content
        FROM department_versions v

        JOIN department_states s
            ON v.project_id = s.project_id
            AND v.department = s.department
            AND v.version = s.approved_version

        WHERE v.project_id = ?
        AND v.department = ?
        AND s.status = 'approved'
    """, (
        project_id,
        department
    )).fetchone()

    if not row:

        raise HTTPException(
            status_code=409,
            detail=(
                f"{department} does not have "
                "an approved version."
            )
        )

    return {
        "version": row["version"],
        "content": json.loads(row["content"])
    }


def validate_source_versions(sources):

    screenplay_version = (
        sources["screenwriter"]["version"]
    )

    director_version = (
        sources["director"]["version"]
    )

    cinematography_version = (
        sources["cinematographer"]["version"]
    )

    director = sources["director"]["content"]

    cinematography = (
        sources["cinematographer"]["content"]
    )

    producer = sources["producer"]["content"]

    checks = [
        (
            director.get(
                "source_screenplay_version"
            ),
            screenplay_version,
            "Director treatment"
        ),
        (
            cinematography.get(
                "source_screenplay_version"
            ),
            screenplay_version,
            "Cinematography screenplay source"
        ),
        (
            cinematography.get(
                "source_director_version"
            ),
            director_version,
            "Cinematography director source"
        ),
        (
            producer.get(
                "source_screenplay_version"
            ),
            screenplay_version,
            "Producer screenplay source"
        ),
        (
            producer.get(
                "source_director_version"
            ),
            director_version,
            "Producer director source"
        ),
        (
            producer.get(
                "source_cinematography_version"
            ),
            cinematography_version,
            "Producer cinematography source"
        ),
    ]

    for actual, expected, label in checks:

        if actual != expected:

            raise HTTPException(
                status_code=409,
                detail=f"{label} is outdated."
            )


def build_document_content(
    project,
    definition,
    source
):

    return {
        "project": {
            "id": project["id"],
            "title": project["title"],
            "genre": project["genre"],
            "runtime": project["runtime"],
            "budget": project["budget"],
            "production_type": project[
                "production_type"
            ],
            "screenplay_language": project[
                "screenplay_language"
            ],
            "dialogue_language": project[
                "dialogue_language"
            ],
        },

        "document_type": definition[
            "document_type"
        ],

        "source_department": definition[
            "department"
        ],

        "source_version": source["version"],

        "data": source["content"],
    }


def sync_single_document(
    db,
    project,
    definition,
    source
):

    project_id = project["id"]

    document_type = definition[
        "document_type"
    ]

    title = (
        f"{project['title']} - "
        f"{definition['title']}"
    )

    content = build_document_content(
        project,
        definition,
        source
    )

    source_hash = fingerprint(content)

    serialized = json.dumps(
        content,
        ensure_ascii=False
    )

    current = db.execute("""
        SELECT *
        FROM documents
        WHERE project_id = ?
        AND document_type = ?
        AND origin = 'generated'
        ORDER BY created_at, id
        LIMIT 1
    """, (
        project_id,
        document_type
    )).fetchone()

    if current:

        document_id = current["id"]

        if (
            current["source_fingerprint"]
            == source_hash
            and current["status"] == "approved"
        ):

            return {
                "action": "unchanged",
                "document": format_document(
                    current
                )
            }

        db.execute("""
            UPDATE documents
            SET
                title = ?,
                content = ?,
                source_department = ?,
                source_version = ?,
                source_fingerprint = ?,
                version = version + 1,
                status = 'approved',
                file_path = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            AND project_id = ?
        """, (
            title,
            serialized,
            definition["department"],
            source["version"],
            source_hash,
            document_id,
            project_id
        ))

        action = "updated"

    else:

        document_id = str(uuid.uuid4())

        db.execute("""
            INSERT INTO documents (
                id,
                project_id,
                document_type,
                title,
                content,
                description,
                source_department,
                source_version,
                source_fingerprint,
                version,
                status,
                origin
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                1, 'approved', 'generated'
            )
        """, (
            document_id,
            project_id,
            document_type,
            title,
            serialized,
            "Synchronized from approved production data.",
            definition["department"],
            source["version"],
            source_hash
        ))

        action = "created"

    document = fetch_document(
        db,
        project_id,
        document_id
    )

    save_version(
        db,
        document,
        feedback=(
            "Synchronized from approved "
            f"{definition['department']} "
            f"version {source['version']}."
        )
    )

    return {
        "action": action,
        "document": format_document(document)
    }


def synchronize_documents(project_id):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        project = ensure_documentation_unlocked(
            db,
            project_id
        )

        sources = {}

        for department in [
            "screenwriter",
            "director",
            "cinematographer",
            "producer"
        ]:

            sources[department] = (
                read_approved_department(
                    db,
                    project_id,
                    department
                )
            )

        validate_source_versions(sources)

        results = []

        for definition in CREATIVE_DOCUMENTS:

            source = sources[
                definition["department"]
            ]

            result = sync_single_document(
                db,
                project,
                definition,
                source
            )

            results.append(result)

        return {
            "project_id": project_id,

            "message": (
                "Approved documents synchronized."
            ),

            "statistics": {
                "total_documents": len(results),

                "created": sum(
                    r["action"] == "created"
                    for r in results
                ),

                "updated": sum(
                    r["action"] == "updated"
                    for r in results
                ),

                "unchanged": sum(
                    r["action"] == "unchanged"
                    for r in results
                ),
            },

            "documents": [
                r["document"]
                for r in results
            ]
        }
