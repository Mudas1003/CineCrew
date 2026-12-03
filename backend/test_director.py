
import asyncio
import json
from pathlib import Path

from core.database import get_db

from directing.storage import (
    get_director_context
)

from directing.vision import (
    generate_director_vision
)

from directing.scene_direction import (
    generate_scene_direction
)


async def main():

    with get_db() as db:

        project = db.execute(
            """
            SELECT p.id, p.title
            FROM projects p
            JOIN department_states d
                ON p.id = d.project_id
            WHERE d.department = 'screenwriter'
            AND d.status = 'approved'
            AND p.title = ?
            ORDER BY p.created_at DESC
            LIMIT 1
            """,
            ("CineCrew Test Film",)
        ).fetchone()

    if not project:

        print(
            "Approved CineCrew Test Film not found."
        )

        return

    project_id = project["id"]

    context = get_director_context(
        project_id
    )

    project = context["project"]

    screenplay = context["screenplay"]

    print(
        f"\nTesting director for: "
        f"{project['title']}"
    )

    print(
        "\n========== CREATIVE VISION ==========\n"
    )

    vision = await generate_director_vision(
        project,
        screenplay,
        mode="quick"
    )

    print(
        json.dumps(
            vision,
            indent=4,
            ensure_ascii=False
        )
    )

    output = {
        "vision": vision,
        "scenes": []
    }

    output_path = (
        Path(__file__).resolve().parent
        / "data"
        / "director_test.json"
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    def save_progress():

        output_path.write_text(
            json.dumps(
                output,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

    save_progress()

    print(
        "\n========== SCENE DIRECTION ==========\n"
    )

    first_scene = screenplay["scenes"][0]

    direction = await generate_scene_direction(
        project=project,
        vision=vision,
        scene=first_scene,
        story_bible=screenplay.get(
            "story_bible", {}
        ),
        mode="quick"
    )

    output["scenes"].append(direction)

    save_progress()

    print(
        json.dumps(
            direction,
            indent=4,
            ensure_ascii=False
        )
    )

    print(
        "\n========== TEST COMPLETED =========="
    )

    print(f"Saved to: {output_path}")


if __name__ == "__main__":

    asyncio.run(main())
