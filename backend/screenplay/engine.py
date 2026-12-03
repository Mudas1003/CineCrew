import time

from fastapi import HTTPException

from screenplay.story_bible import generate_story_bible
from screenplay.outline import generate_scene_outline
from screenplay.writer import write_screenplay_scene

from screenplay.storage import (
    get_project_data,
    save_initial_screenplay
)

from core.database import get_db


async def generate_complete_screenplay(project_id):

    start = time.perf_counter()

    project = get_project_data(project_id)

    with get_db() as db:

        existing = db.execute(
            """
            SELECT id
            FROM screenplay_scenes
            WHERE project_id = ?
            LIMIT 1
            """,
            (project_id,)
        ).fetchone()

        if existing:

            raise HTTPException(
                status_code=409,
                detail=(
                    "Screenplay already exists. "
                    "Use the revision endpoint."
                )
            )

    print(
        f"\n[SCREENPLAY] Production: "
        f"{project['title']}",
        flush=True
    )

    bible = await generate_story_bible(
        project
    )

    outline = await generate_scene_outline(
        project,
        bible
    )

    scenes = []

    continuity = []

    total = len(outline)

    for index, scene_outline in enumerate(outline):

        print(
            f"[SCREENPLAY] Progress: "
            f"{index + 1}/{total}",
            flush=True
        )

        next_scene = (
            outline[index + 1]
            if index + 1 < total
            else None
        )

        scene = await write_screenplay_scene(
            project=project,
            story_bible=bible,
            scene_outline=scene_outline,
            previous_scenes=continuity,
            next_scene=next_scene
        )

        scenes.append(scene)

        continuity.append({
            "scene_number": scene["scene_number"],
            "summary": scene["continuity_summary"]
        })

    screenplay = save_initial_screenplay(
        project_id=project_id,
        story_bible=bible,
        outline=outline,
        scenes=scenes
    )

    screenplay["execution_time"] = round(
        time.perf_counter() - start,
        2
    )

    print(
        "[SCREENPLAY] Saved to database.",
        flush=True
    )

    return screenplay