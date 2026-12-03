
import time

from directing.storage import (
    get_director_context,
    save_director_treatment
)

from directing.vision import (
    generate_director_vision
)

from directing.scene_direction import (
    generate_scene_direction
)


async def generate_complete_direction(
    project_id,
    mode="professional"
):

    if mode not in {"quick", "professional"}:

        raise ValueError(
            "Invalid generation mode."
        )

    start = time.perf_counter()

    context = get_director_context(
        project_id
    )

    project = context["project"]

    screenplay = context["screenplay"]

    department = context["department"]

    screenplay_version = screenplay["version"]

    expected_version = department[
        "current_version"
    ]

    print(
        "\n========== DIRECTOR STARTED ==========",
        flush=True
    )

    print(
        f"[DIRECTOR] Film: {project['title']}",
        flush=True
    )

    print(
        f"[DIRECTOR] Screenplay version: "
        f"{screenplay_version}",
        flush=True
    )

    vision = await generate_director_vision(
        project=project,
        screenplay=screenplay,
        mode=mode
    )

    scenes = screenplay["scenes"]

    directions = []

    for index, scene in enumerate(scenes):

        previous_direction = None

        if directions:

            previous = directions[-1]

            previous_direction = {
                "scene_number": previous[
                    "scene_number"
                ],
                "closing_beat": previous[
                    "closing_beat"
                ],
                "continuity_notes": previous[
                    "continuity_notes"
                ],
                "costumes": previous[
                    "costumes"
                ],
                "makeup_and_hair": previous[
                    "makeup_and_hair"
                ]
            }

        next_scene = None

        if index + 1 < len(scenes):

            upcoming = scenes[index + 1]

            next_scene = {
                "scene_number": upcoming[
                    "scene_number"
                ],
                "heading": upcoming["heading"],
                "summary": upcoming.get(
                    "continuity_summary", ""
                )
            }

        print(
            f"[DIRECTOR] Processing scene "
            f"{index + 1}/{len(scenes)}",
            flush=True
        )

        direction = await generate_scene_direction(
            project=project,
            vision=vision,
            scene=scene,
            story_bible=screenplay.get(
                "story_bible", {}
            ),
            previous_direction=previous_direction,
            next_scene=next_scene,
            mode=mode
        )

        directions.append(direction)

    treatment = save_director_treatment(
        project_id=project_id,
        screenplay_version=screenplay_version,
        vision=vision,
        scenes=directions,
        expected_version=expected_version,
        feedback="AI director treatment generation"
    )

    elapsed = round(
        time.perf_counter() - start,
        2
    )

    treatment["execution_time"] = elapsed

    print(
        f"[DIRECTOR] Completed in {elapsed}s",
        flush=True
    )

    return treatment
