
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
    tags=["Production Schedule"]
)


DayStatus = Literal[
    "planned",
    "confirmed",
    "in_progress",
    "completed",
    "cancelled"
]


ActivityType = Literal[
    "scene",
    "setup",
    "rehearsal",
    "break",
    "meal",
    "company_move",
    "backup",
    "wrap",
    "other"
]


class ShootingDayRequest(BaseModel):

    shoot_date: Optional[date] = None

    title: str = Field(
        default="Shooting Day",
        min_length=1,
        max_length=200
    )

    location: str = Field(
        default="",
        max_length=1000
    )

    call_time: str = "07:00"

    wrap_time: str = "18:00"

    status: DayStatus = "planned"

    notes: str = Field(
        default="",
        max_length=5000
    )


class ScheduleItemRequest(BaseModel):

    activity_type: ActivityType = "scene"

    title: str = Field(
        min_length=1,
        max_length=200
    )

    scene_number: Optional[int] = Field(
        default=None,
        ge=1
    )

    start_time: str

    duration_minutes: int = Field(
        default=60,
        ge=1,
        le=1440
    )

    location: str = Field(
        default="",
        max_length=1000
    )

    cast_ids: list[str] = Field(
        default_factory=list
    )

    crew_ids: list[str] = Field(
        default_factory=list
    )

    notes: str = Field(
        default="",
        max_length=5000
    )


class GenerateScheduleRequest(BaseModel):

    first_shoot_date: Optional[date] = None

    call_time: str = "07:00"

    working_hours: int = Field(
        default=10,
        ge=4,
        le=16
    )

    minutes_per_shot: int = Field(
        default=20,
        ge=5,
        le=180
    )

    setup_minutes: int = Field(
        default=60,
        ge=15,
        le=180
    )

    meal_break_minutes: int = Field(
        default=45,
        ge=15,
        le=120
    )

    wrap_minutes: int = Field(
        default=30,
        ge=15,
        le=120
    )

    company_move_minutes: int = Field(
        default=45,
        ge=15,
        le=180
    )

    group_by_location: bool = True


class PersonnelCallRequest(BaseModel):

    member_id: str

    call_time: str

    notes: str = Field(
        default="",
        max_length=2000
    )


def init_production_schedule():

    with get_db() as db:

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_shooting_days (

                id TEXT PRIMARY KEY,

                project_id TEXT NOT NULL,

                day_number INTEGER NOT NULL,

                shoot_date TEXT,

                title TEXT NOT NULL,

                location TEXT DEFAULT '',

                call_time TEXT NOT NULL,

                wrap_time TEXT NOT NULL,

                status TEXT DEFAULT 'planned',

                notes TEXT DEFAULT '',

                source_screenplay_version INTEGER,

                source_cinematography_version INTEGER,

                created_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                UNIQUE(project_id, day_number),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_schedule_items (

                id TEXT PRIMARY KEY,

                project_id TEXT NOT NULL,

                day_id TEXT NOT NULL,

                activity_type TEXT NOT NULL,

                title TEXT NOT NULL,

                scene_number INTEGER,

                start_time TEXT NOT NULL,

                duration_minutes INTEGER NOT NULL,

                location TEXT DEFAULT '',

                cast_ids TEXT DEFAULT '[]',

                crew_ids TEXT DEFAULT '[]',

                notes TEXT DEFAULT '',

                created_at TEXT
                    DEFAULT CURRENT_TIMESTAMP,

                CHECK(duration_minutes > 0),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE,

                FOREIGN KEY(day_id)
                    REFERENCES production_shooting_days(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS
            production_personnel_calls (

                id TEXT PRIMARY KEY,

                project_id TEXT NOT NULL,

                day_id TEXT NOT NULL,

                member_id TEXT NOT NULL,

                call_time TEXT NOT NULL,

                notes TEXT DEFAULT '',

                UNIQUE(day_id, member_id),

                FOREIGN KEY(project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE,

                FOREIGN KEY(day_id)
                    REFERENCES production_shooting_days(id)
                    ON DELETE CASCADE,

                FOREIGN KEY(member_id)
                    REFERENCES crew_members(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_schedule_items_day
            ON production_schedule_items(
                day_id,
                start_time
            )
            """
        )


def time_to_minutes(value):

    try:

        parts = value.split(":")

        if (
            len(parts) != 2
            or len(parts[0]) != 2
            or len(parts[1]) != 2
        ):

            raise ValueError()

        hour = int(parts[0])
        minute = int(parts[1])

        if not (
            0 <= hour <= 23
            and 0 <= minute <= 59
        ):

            raise ValueError()

        return hour * 60 + minute

    except (ValueError, AttributeError):

        raise HTTPException(
            422,
            "Time must use HH:MM format."
        )


def minutes_to_time(value):

    if not 0 <= value <= 1439:

        raise HTTPException(
            422,
            "Overnight schedules are not supported yet."
        )

    return f"{value // 60:02d}:{value % 60:02d}"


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


def fetch_day(db, project_id, day_id):

    record = db.execute(
        """
        SELECT *
        FROM production_shooting_days
        WHERE project_id = ?
        AND id = ?
        """,
        (project_id, day_id)
    ).fetchone()

    if not record:

        raise HTTPException(
            404,
            "Shooting day not found."
        )

    return dict(record)


def fetch_item(db, project_id, day_id, item_id):

    record = db.execute(
        """
        SELECT *
        FROM production_schedule_items
        WHERE project_id = ?
        AND day_id = ?
        AND id = ?
        """,
        (project_id, day_id, item_id)
    ).fetchone()

    if not record:

        raise HTTPException(
            404,
            "Schedule item not found."
        )

    return format_item(record)


def format_item(record):

    item = dict(record)

    item["cast_ids"] = json.loads(
        item["cast_ids"]
    )

    item["crew_ids"] = json.loads(
        item["crew_ids"]
    )

    end = (
        time_to_minutes(item["start_time"])
        + item["duration_minutes"]
    )

    item["end_time"] = minutes_to_time(end)

    return item


def fetch_day_items(db, project_id, day_id):

    records = db.execute(
        """
        SELECT *
        FROM production_schedule_items
        WHERE project_id = ?
        AND day_id = ?
        ORDER BY start_time, created_at
        """,
        (project_id, day_id)
    ).fetchall()

    return [
        format_item(record)
        for record in records
    ]


def fetch_personnel_calls(db, project_id, day_id):

    records = db.execute(
        """
        SELECT
            c.*,
            m.name,
            m.role,
            m.member_type,
            m.character_name,
            m.department,
            m.phone,
            m.email
        FROM production_personnel_calls c
        JOIN crew_members m
            ON c.member_id = m.id
            AND c.project_id = m.project_id
        WHERE c.project_id = ?
        AND c.day_id = ?
        ORDER BY c.call_time, m.name
        """,
        (project_id, day_id)
    ).fetchall()

    return [
        dict(record)
        for record in records
    ]


def extract_location(heading):

    heading = str(heading).strip().upper()

    for prefix in [
        "INT./EXT.",
        "EXT./INT.",
        "INT/EXT.",
        "INT.",
        "EXT."
    ]:

        if heading.startswith(prefix):

            heading = heading[
                len(prefix):
            ].strip()

            break

    for suffix in [
        " - DAY",
        " - NIGHT",
        " - MORNING",
        " - EVENING",
        " - AFTERNOON",
        " - DAWN",
        " - DUSK",
        " – DAY",
        " – NIGHT"
    ]:

        if heading.endswith(suffix):

            heading = heading[
                :-len(suffix)
            ].strip()

            break

    return heading or "LOCATION TBD"


def build_scene_requirements(context):

    shotlists = {
        scene["scene_number"]: scene
        for scene in context[
            "cinematography"
        ]["scenes"]
    }

    requirements = []

    for scene in context["screenplay"]["scenes"]:

        number = scene["scene_number"]

        characters = []

        for block in scene.get("blocks", []):

            if block.get("type") == "character":

                name = str(
                    block.get("text", "")
                ).strip().upper()

                if name and name not in characters:

                    characters.append(name)

        shots = shotlists.get(
            number, {}
        ).get("shots", [])

        requirements.append({
            "scene_number": number,

            "heading": scene["heading"],

            "location": extract_location(
                scene["heading"]
            ),

            "characters": characters,

            "total_shots": len(shots),

            "estimated_screen_duration":
                scene.get("estimated_duration", 0)
        })

    return requirements


def validate_day_times(call_time, wrap_time):

    start = time_to_minutes(call_time)
    end = time_to_minutes(wrap_time)

    if end <= start:

        raise HTTPException(
            422,
            "Wrap time must be after call time."
        )

    return start, end


def validate_member_ids(
    db,
    project_id,
    member_ids,
    member_type
):

    unique_ids = list(dict.fromkeys(member_ids))

    for member_id in unique_ids:

        member = db.execute(
            """
            SELECT id, member_type
            FROM crew_members
            WHERE project_id = ?
            AND id = ?
            """,
            (project_id, member_id)
        ).fetchone()

        if not member:

            raise HTTPException(
                422,
                f"Invalid member ID: {member_id}"
            )

        if member["member_type"] != member_type:

            raise HTTPException(
                422,
                f"Member must belong to {member_type}."
            )

    return unique_ids


def validate_item(
    db,
    context,
    day,
    request,
    exclude_item_id=None
):

    project_id = day["project_id"]

    start = time_to_minutes(
        request.start_time
    )

    end = start + request.duration_minutes

    day_start, day_end = validate_day_times(
        day["call_time"],
        day["wrap_time"]
    )

    if start < day_start or end > day_end:

        raise HTTPException(
            422,
            "Activity must fit within shooting day hours."
        )

    if not request.title.strip():

        raise HTTPException(
            422,
            "Activity title cannot be empty."
        )

    if request.activity_type == "scene":

        valid_scenes = {
            scene["scene_number"]
            for scene in context[
                "screenplay"
            ]["scenes"]
        }

        if request.scene_number not in valid_scenes:

            raise HTTPException(
                422,
                "Select a valid screenplay scene."
            )

    elif request.scene_number is not None:

        raise HTTPException(
            422,
            "Only scene activities can have a scene number."
        )

    existing = fetch_day_items(
        db,
        project_id,
        day["id"]
    )

    for item in existing:

        if item["id"] == exclude_item_id:
            continue

        item_start = time_to_minutes(
            item["start_time"]
        )

        item_end = (
            item_start
            + item["duration_minutes"]
        )

        if start < item_end and end > item_start:

            raise HTTPException(
                409,
                f"Time conflict with: {item['title']}"
            )

    cast_ids = validate_member_ids(
        db,
        project_id,
        request.cast_ids,
        "cast"
    )

    crew_ids = validate_member_ids(
        db,
        project_id,
        request.crew_ids,
        "crew"
    )

    return cast_ids, crew_ids


def insert_day(
    db,
    project_id,
    context,
    request
):

    validate_day_times(
        request.call_time,
        request.wrap_time
    )

    if not request.title.strip():

        raise HTTPException(
            422,
            "Shooting day title cannot be empty."
        )

    if request.shoot_date:

        existing = db.execute(
            """
            SELECT id
            FROM production_shooting_days
            WHERE project_id = ?
            AND shoot_date = ?
            AND status != 'cancelled'
            """,
            (
                project_id,
                request.shoot_date.isoformat()
            )
        ).fetchone()

        if existing and request.status != "cancelled":

            raise HTTPException(
                409,
                "A shooting day already exists on this date."
            )

    record = db.execute(
        """
        SELECT COALESCE(MAX(day_number), 0) AS last_day
        FROM production_shooting_days
        WHERE project_id = ?
        """,
        (project_id,)
    ).fetchone()

    day_number = record["last_day"] + 1

    day_id = str(uuid.uuid4())

    db.execute(
        """
        INSERT INTO production_shooting_days (
            id,
            project_id,
            day_number,
            shoot_date,
            title,
            location,
            call_time,
            wrap_time,
            status,
            notes,
            source_screenplay_version,
            source_cinematography_version
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            day_id,
            project_id,
            day_number,

            request.shoot_date.isoformat()
            if request.shoot_date else None,

            request.title.strip(),
            request.location,
            request.call_time,
            request.wrap_time,
            request.status,
            request.notes,

            context["screenplay"]["version"],

            context["cinematography"]["version"]
        )
    )

    return fetch_day(
        db, project_id, day_id
    )


def insert_item(
    db,
    project_id,
    day_id,
    request
):

    item_id = str(uuid.uuid4())

    db.execute(
        """
        INSERT INTO production_schedule_items (
            id,
            project_id,
            day_id,
            activity_type,
            title,
            scene_number,
            start_time,
            duration_minutes,
            location,
            cast_ids,
            crew_ids,
            notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item_id,
            project_id,
            day_id,
            request.activity_type,
            request.title.strip(),
            request.scene_number,
            request.start_time,
            request.duration_minutes,
            request.location,

            json.dumps(
                list(dict.fromkeys(request.cast_ids))
            ),

            json.dumps(
                list(dict.fromkeys(request.crew_ids))
            ),

            request.notes
        )
    )

    return fetch_item(
        db,
        project_id,
        day_id,
        item_id
    )


def build_schedule_response(
    db,
    project_id,
    context
):

    requirements = build_scene_requirements(
        context
    )

    scene_map = {
        scene["scene_number"]: scene
        for scene in requirements
    }

    records = db.execute(
        """
        SELECT *
        FROM production_shooting_days
        WHERE project_id = ?
        ORDER BY day_number
        """,
        (project_id,)
    ).fetchall()

    days = []
    scheduled_scenes = set()
    shooting_minutes = 0
    total_activity_minutes = 0
    warnings = []

    for record in records:

        day = dict(record)

        day["items"] = fetch_day_items(
            db,
            project_id,
            day["id"]
        )

        day["personnel_calls"] = fetch_personnel_calls(
            db,
            project_id,
            day["id"]
        )

        day["total_activity_minutes"] = sum(
            item["duration_minutes"]
            for item in day["items"]
        )

        day["shooting_minutes"] = sum(
            item["duration_minutes"]
            for item in day["items"]
            if item["activity_type"] == "scene"
        )

        day["source_outdated"] = (
            day["source_screenplay_version"]
            != context["screenplay"]["version"]
            or day["source_cinematography_version"]
            != context["cinematography"]["version"]
        )

        if day["status"] != "cancelled":

            if day["source_outdated"]:

                warnings.append(
                    f"Day {day['day_number']} uses outdated creative versions."
                )

            else:

                for item in day["items"]:

                    if item["activity_type"] == "scene":

                        number = item["scene_number"]

                        if number in scene_map:

                            scheduled_scenes.add(number)

                shooting_minutes += day["shooting_minutes"]

                total_activity_minutes += day[
                    "total_activity_minutes"
                ]

        days.append(day)

    unscheduled = [
        scene
        for scene in requirements
        if scene["scene_number"]
        not in scheduled_scenes
    ]

    total_shots = sum(
        scene["total_shots"]
        for scene in requirements
    )

    scheduled_shots = sum(
        scene_map[number]["total_shots"]
        for number in scheduled_scenes
    )

    total_scenes = len(requirements)

    coverage = (
        round(
            len(scheduled_scenes)
            / total_scenes * 100,
            2
        )
        if total_scenes else 0
    )

    return {
        "project_id": project_id,

        "source_screenplay_version":
            context["screenplay"]["version"],

        "source_cinematography_version":
            context["cinematography"]["version"],

        "days": days,

        "scene_requirements": requirements,

        "unscheduled_scenes": unscheduled,

        "warnings": warnings,

        "statistics": {

            "total_days": len([
                day
                for day in days
                if day["status"] != "cancelled"
            ]),

            "total_scenes": total_scenes,

            "scheduled_scenes": len(
                scheduled_scenes
            ),

            "unscheduled_scenes": len(
                unscheduled
            ),

            "total_shots": total_shots,

            "scheduled_shots": scheduled_shots,

            "shooting_minutes": shooting_minutes,

            "total_activity_minutes":
                total_activity_minutes,

            "scene_coverage_percentage":
                coverage
        }
    }


@router.get("/{project_id}/producer/schedule")
def get_schedule(project_id: str):

    with get_db() as db:

        db.execute("BEGIN")

        context = read_producer_context(
            db, project_id
        )

        return build_schedule_response(
            db,
            project_id,
            context
        )


@router.post("/{project_id}/producer/schedule/generate")
def generate_schedule(
    project_id: str,
    request: GenerateScheduleRequest
):

    from datetime import timedelta

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        existing = db.execute(
            """
            SELECT COUNT(*) AS total
            FROM production_shooting_days
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

        if existing["total"] > 0:

            raise HTTPException(
                409,
                "A shooting schedule already exists. "
                "Edit existing days or remove them first."
            )

        scenes = build_scene_requirements(
            context
        )

        if not scenes:

            raise HTTPException(
                409,
                "No approved scenes found."
            )

        if request.group_by_location:

            scenes.sort(
                key=lambda scene: (
                    scene["location"],
                    scene["scene_number"]
                )
            )

        start = time_to_minutes(
            request.call_time
        )

        end = start + request.working_hours * 60

        if end > 1439:

            raise HTTPException(
                422,
                "Shooting day cannot extend past midnight."
            )

        available = (
            end
            - start
            - request.setup_minutes
            - request.meal_break_minutes
            - request.wrap_minutes
        )

        if available <= 0:

            raise HTTPException(
                422,
                "Not enough time for shooting activities."
            )

        members = db.execute(
            """
            SELECT *
            FROM crew_members
            WHERE project_id = ?
            AND status = 'confirmed'
            """,
            (project_id,)
        ).fetchall()

        cast_map = {}

        crew_ids = []

        for member in members:

            if member["member_type"] == "cast":

                character = member[
                    "character_name"
                ].strip().upper()

                cast_map.setdefault(
                    character, []
                ).append(member["id"])

            else:

                crew_ids.append(member["id"])

        day_groups = []
        current_group = []
        used_minutes = 0
        last_location = None

        for scene in scenes:

            duration = max(
                30,
                scene["total_shots"]
                * request.minutes_per_shot
            )

            if duration > available:

                raise HTTPException(
                    422,
                    f"Scene {scene['scene_number']} "
                    "requires more than one shooting day. "
                    "Increase working hours or reduce "
                    "minutes per shot."
                )

            move = (
                request.company_move_minutes
                if current_group
                and last_location != scene["location"]
                else 0
            )

            if (
                current_group
                and used_minutes + duration + move
                > available
            ):

                day_groups.append(current_group)

                current_group = []
                used_minutes = 0
                move = 0

            current_group.append({
                **scene,
                "shooting_minutes": duration,
                "move_minutes": move
            })

            used_minutes += duration + move

            last_location = scene["location"]

        if current_group:

            day_groups.append(current_group)

        for index, group in enumerate(day_groups):

            shoot_date = (
                request.first_shoot_date
                + timedelta(days=index)
                if request.first_shoot_date
                else None
            )

            locations = list(dict.fromkeys(
                scene["location"]
                for scene in group
            ))

            day = insert_day(
                db,
                project_id,
                context,
                ShootingDayRequest(
                    shoot_date=shoot_date,
                    title=f"Shooting Day {index + 1}",
                    location=" / ".join(locations),
                    call_time=request.call_time,
                    wrap_time=minutes_to_time(end),
                    notes=(
                        "Automatically generated draft. "
                        "Verify availability and permissions."
                    )
                )
            )

            cursor = start

            def add_activity(
                activity_type,
                title,
                duration,
                location="",
                scene_number=None,
                cast_ids=None,
                assigned_crew=None,
                notes=""
            ):

                nonlocal cursor

                activity = ScheduleItemRequest(
                    activity_type=activity_type,
                    title=title,
                    scene_number=scene_number,
                    start_time=minutes_to_time(cursor),
                    duration_minutes=duration,
                    location=location,
                    cast_ids=cast_ids or [],
                    crew_ids=assigned_crew or [],
                    notes=notes
                )

                validate_item(
                    db,
                    context,
                    day,
                    activity
                )

                insert_item(
                    db,
                    project_id,
                    day["id"],
                    activity
                )

                cursor += duration

            add_activity(
                "setup",
                "Crew call, camera and lighting setup",
                request.setup_minutes,
                group[0]["location"],
                assigned_crew=crew_ids
            )

            meal_added = False
            required_members = set(crew_ids)

            for scene in group:

                if (
                    not meal_added
                    and cursor
                    + scene["move_minutes"]
                    + scene["shooting_minutes"]
                    > start + 240
                ):

                    add_activity(
                        "meal",
                        "Meal break",
                        request.meal_break_minutes
                    )

                    meal_added = True

                if scene["move_minutes"]:

                    add_activity(
                        "company_move",
                        f"Move to {scene['location']}",
                        scene["move_minutes"],
                        scene["location"],
                        assigned_crew=crew_ids
                    )

                cast_ids = []

                for character in scene["characters"]:

                    cast_ids.extend(
                        cast_map.get(character, [])
                    )

                cast_ids = list(dict.fromkeys(
                    cast_ids
                ))

                required_members.update(cast_ids)

                add_activity(
                    "scene",

                    f"Scene {scene['scene_number']} "
                    f"- {scene['heading']}"[:200],

                    scene["shooting_minutes"],

                    scene["location"],

                    scene_number=scene["scene_number"],

                    cast_ids=cast_ids,

                    assigned_crew=crew_ids,

                    notes=(
                        f"Shots: {scene['total_shots']}. "
                        f"Characters: "
                        f"{', '.join(scene['characters'])}"
                    )
                )

            if not meal_added:

                add_activity(
                    "meal",
                    "Meal / refreshment break",
                    request.meal_break_minutes
                )

            add_activity(
                "wrap",
                "Data backup, pack-up and day wrap",
                request.wrap_minutes,
                group[-1]["location"],
                assigned_crew=crew_ids
            )

            db.execute(
                """
                UPDATE production_shooting_days
                SET wrap_time = ?
                WHERE id = ?
                AND project_id = ?
                """,
                (
                    minutes_to_time(cursor),
                    day["id"],
                    project_id
                )
            )

            for member_id in required_members:

                db.execute(
                    """
                    INSERT INTO production_personnel_calls (
                        id,
                        project_id,
                        day_id,
                        member_id,
                        call_time,
                        notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        project_id,
                        day["id"],
                        member_id,
                        request.call_time,
                        "Draft call time; confirm individually."
                    )
                )

        return {
            "message": "Shooting schedule generated.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.post("/{project_id}/producer/schedule/days")
def create_shooting_day(
    project_id: str,
    request: ShootingDayRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        day = insert_day(
            db,
            project_id,
            context,
            request
        )

        return {
            "message": "Shooting day created.",
            "day": day,
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.put(
    "/{project_id}/producer/schedule/days/{day_id}"
)
def update_shooting_day(
    project_id: str,
    day_id: str,
    request: ShootingDayRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        fetch_day(
            db, project_id, day_id
        )

        start, end = validate_day_times(
            request.call_time,
            request.wrap_time
        )

        if not request.title.strip():

            raise HTTPException(
                422,
                "Title cannot be empty."
            )

        if request.shoot_date:

            conflict = db.execute(
                """
                SELECT id
                FROM production_shooting_days
                WHERE project_id = ?
                AND shoot_date = ?
                AND id != ?
                AND status != 'cancelled'
                """,
                (
                    project_id,
                    request.shoot_date.isoformat(),
                    day_id
                )
            ).fetchone()

            if conflict and request.status != "cancelled":

                raise HTTPException(
                    409,
                    "Another shooting day uses this date."
                )

        items = fetch_day_items(
            db,
            project_id,
            day_id
        )

        for item in items:

            item_start = time_to_minutes(
                item["start_time"]
            )

            item_end = (
                item_start
                + item["duration_minutes"]
            )

            if item_start < start or item_end > end:

                raise HTTPException(
                    409,
                    f"Activity outside new hours: "
                    f"{item['title']}"
                )

        calls = fetch_personnel_calls(
            db,
            project_id,
            day_id
        )

        for call in calls:

            value = time_to_minutes(
                call["call_time"]
            )

            if not start <= value < end:

                raise HTTPException(
                    409,
                    f"Call time outside new hours: "
                    f"{call['name']}"
                )

        db.execute(
            """
            UPDATE production_shooting_days
            SET shoot_date = ?,
                title = ?,
                location = ?,
                call_time = ?,
                wrap_time = ?,
                status = ?,
                notes = ?
            WHERE project_id = ?
            AND id = ?
            """,
            (
                request.shoot_date.isoformat()
                if request.shoot_date else None,

                request.title.strip(),
                request.location,
                request.call_time,
                request.wrap_time,
                request.status,
                request.notes,
                project_id,
                day_id
            )
        )

        return {
            "message": "Shooting day updated.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.delete(
    "/{project_id}/producer/schedule/days/{day_id}"
)
def delete_shooting_day(
    project_id: str,
    day_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        day = fetch_day(
            db, project_id, day_id
        )

        if day["status"] == "completed":

            raise HTTPException(
                409,
                "Completed shooting days cannot be deleted."
            )

        db.execute(
            """
            DELETE FROM production_shooting_days
            WHERE project_id = ?
            AND id = ?
            """,
            (project_id, day_id)
        )

        return {
            "message": "Shooting day deleted.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.post(
    "/{project_id}/producer/schedule/days/{day_id}/items"
)
def create_schedule_item(
    project_id: str,
    day_id: str,
    request: ScheduleItemRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        day = fetch_day(
            db, project_id, day_id
        )

        validate_item(
            db,
            context,
            day,
            request
        )

        item = insert_item(
            db,
            project_id,
            day_id,
            request
        )

        return {
            "message": "Activity added.",
            "item": item,
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.put(
    "/{project_id}/producer/schedule/days/{day_id}/items/{item_id}"
)
def update_schedule_item(
    project_id: str,
    day_id: str,
    item_id: str,
    request: ScheduleItemRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        day = fetch_day(
            db, project_id, day_id
        )

        fetch_item(
            db,
            project_id,
            day_id,
            item_id
        )

        cast_ids, crew_ids = validate_item(
            db,
            context,
            day,
            request,
            exclude_item_id=item_id
        )

        db.execute(
            """
            UPDATE production_schedule_items
            SET activity_type = ?,
                title = ?,
                scene_number = ?,
                start_time = ?,
                duration_minutes = ?,
                location = ?,
                cast_ids = ?,
                crew_ids = ?,
                notes = ?
            WHERE project_id = ?
            AND day_id = ?
            AND id = ?
            """,
            (
                request.activity_type,
                request.title.strip(),
                request.scene_number,
                request.start_time,
                request.duration_minutes,
                request.location,
                json.dumps(cast_ids),
                json.dumps(crew_ids),
                request.notes,
                project_id,
                day_id,
                item_id
            )
        )

        return {
            "message": "Activity updated.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.delete(
    "/{project_id}/producer/schedule/days/{day_id}/items/{item_id}"
)
def delete_schedule_item(
    project_id: str,
    day_id: str,
    item_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        fetch_item(
            db,
            project_id,
            day_id,
            item_id
        )

        db.execute(
            """
            DELETE FROM production_schedule_items
            WHERE project_id = ?
            AND day_id = ?
            AND id = ?
            """,
            (
                project_id,
                day_id,
                item_id
            )
        )

        return {
            "message": "Activity deleted.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.put(
    "/{project_id}/producer/schedule/days/{day_id}/calls"
)
def save_personnel_call(
    project_id: str,
    day_id: str,
    request: PersonnelCallRequest
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        day = fetch_day(
            db, project_id, day_id
        )

        member = db.execute(
            """
            SELECT id
            FROM crew_members
            WHERE project_id = ?
            AND id = ?
            """,
            (
                project_id,
                request.member_id
            )
        ).fetchone()

        if not member:

            raise HTTPException(
                404,
                "Cast or crew member not found."
            )

        call = time_to_minutes(
            request.call_time
        )

        start, end = validate_day_times(
            day["call_time"],
            day["wrap_time"]
        )

        if not start <= call < end:

            raise HTTPException(
                422,
                "Call time must be within shooting day hours."
            )

        db.execute(
            """
            INSERT INTO production_personnel_calls (
                id,
                project_id,
                day_id,
                member_id,
                call_time,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?)

            ON CONFLICT(day_id, member_id)
            DO UPDATE SET
                call_time = excluded.call_time,
                notes = excluded.notes
            """,
            (
                str(uuid.uuid4()),
                project_id,
                day_id,
                request.member_id,
                request.call_time,
                request.notes
            )
        )

        return {
            "message": "Personnel call time saved.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }


@router.delete(
    "/{project_id}/producer/schedule/days/{day_id}/calls/{member_id}"
)
def delete_personnel_call(
    project_id: str,
    day_id: str,
    member_id: str
):

    with get_db() as db:

        db.execute("BEGIN IMMEDIATE")

        context = read_producer_context(
            db, project_id
        )

        fetch_day(
            db, project_id, day_id
        )

        db.execute(
            """
            DELETE FROM production_personnel_calls
            WHERE project_id = ?
            AND day_id = ?
            AND member_id = ?
            """,
            (
                project_id,
                day_id,
                member_id
            )
        )

        return {
            "message": "Personnel call removed.",
            **build_schedule_response(
                db,
                project_id,
                context
            )
        }
