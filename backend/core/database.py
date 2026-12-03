import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.environ.get("CINECREW_DATA_DIR") or BASE_DIR / "data").expanduser().resolve()
DOCUMENTS_DIR = Path(os.environ.get("CINECREW_DOCUMENTS_DIR") or (DATA_DIR / "documents" if os.getenv("CINECREW_DATA_DIR") else BASE_DIR / "documents")).expanduser().resolve()

DATA_DIR.mkdir(parents=True, exist_ok=True)
DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = DATA_DIR / "cinecrew.db"


@contextmanager
def get_db():

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")

    try:

        yield connection

        connection.commit()

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()


def init_db():

    with get_db() as db:

        db.execute("PRAGMA journal_mode = WAL")

        db.executescript("""

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            genre TEXT NOT NULL,
            story TEXT NOT NULL,
            budget REAL NOT NULL DEFAULT 0,
            runtime INTEGER NOT NULL,
            production_type TEXT NOT NULL,
            screenplay_language TEXT NOT NULL,
            dialogue_language TEXT NOT NULL,
            creative_instructions TEXT DEFAULT '',
            current_stage TEXT DEFAULT 'screenwriter',
            status TEXT DEFAULT 'draft',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS department_states (
            project_id TEXT NOT NULL,
            department TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            current_version INTEGER DEFAULT 0,
            approved_version INTEGER,
            approved_at TEXT,

            PRIMARY KEY (project_id, department),

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS department_versions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            department TEXT NOT NULL,
            version INTEGER NOT NULL,
            content TEXT NOT NULL,
            feedback TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            UNIQUE(project_id, department, version),

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS screenplay_scenes (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            scene_number INTEGER NOT NULL,
            heading TEXT NOT NULL,
            content TEXT NOT NULL,
            estimated_duration REAL DEFAULT 0,
            version INTEGER DEFAULT 1,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

            UNIQUE(project_id, scene_number),

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS scene_revisions (
            id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            heading TEXT NOT NULL,
            content TEXT NOT NULL,
            feedback TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            UNIQUE(scene_id, version),

            FOREIGN KEY (scene_id)
                REFERENCES screenplay_scenes(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            document_type TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT DEFAULT '{}',
            file_path TEXT,
            version INTEGER DEFAULT 1,
            status TEXT DEFAULT 'draft',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS production_tasks (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            description TEXT DEFAULT '',
            assigned_to TEXT DEFAULT '',
            due_date TEXT,
            priority TEXT DEFAULT 'medium',
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS payments (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            recipient TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT DEFAULT '',
            total_amount_paise INTEGER NOT NULL DEFAULT 0,
            paid_amount_paise INTEGER NOT NULL DEFAULT 0,
            due_date TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            CHECK(total_amount_paise >= 0),
            CHECK(paid_amount_paise >= 0),
            CHECK(paid_amount_paise <= total_amount_paise),

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS crew_members (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            character_name TEXT DEFAULT '',
            email TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (project_id)
                REFERENCES projects(id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_documents_project
            ON documents(project_id);

        CREATE INDEX IF NOT EXISTS idx_versions_project
            ON department_versions(project_id, department);

        CREATE INDEX IF NOT EXISTS idx_tasks_project
            ON production_tasks(project_id);

        """)

    print(
        f"[CINECREW] Database ready: {DATABASE_PATH}",
        flush=True
    )