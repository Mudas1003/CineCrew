
import json

from core.department_context import compact_json

from core.llm import generate_response
from screenplay.utils import parse_ai_json


DIRECTION_FIELDS = [
    "scene_objective",
    "emotional_tone",
    "opening_beat",
    "closing_beat",
    "blocking",
    "performance_direction",
    "dialogue_delivery",
    "facial_expressions",
    "body_language",
    "costumes",
    "makeup_and_hair",
    "set_design",
    "props",
    "visual_approach",
    "lighting_mood",
    "sound_and_music",
    "editing_notes",
    "continuity_notes",
    "rehearsal_notes",
    "production_considerations"
]


def normalize_direction_value(value):

    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, list):

        parts = []

        for item in value:

            text = normalize_direction_value(item)

            if text:
                parts.append(f"- {text}")

        return "\n".join(parts)

    if isinstance(value, dict):

        parts = []

        for key, item in value.items():

            text = normalize_direction_value(item)

            if text:

                label = str(key).replace(
                    "_", " "
                ).title()

                parts.append(
                    f"{label}: {text}"
                )

        return "\n".join(parts)

    return ""


def screenplay_to_text(scene):

    lines = [scene["heading"]]

    for block in scene.get("blocks", []):

        block_type = block.get("type")
        text = block.get("text", "")

        if block_type == "character":

            lines.append(
                f"\n{text.upper()}"
            )

        elif block_type == "parenthetical":

            lines.append(
                f"({text.strip('()')})"
            )

        elif block_type == "camera":

            lines.append(
                f"CAMERA: {text}"
            )

        else:

            lines.append(text)

    return "\n".join(lines)


def get_scene_characters(scene):

    characters = []

    for block in scene.get("blocks", []):

        if block.get("type") == "character":

            name = block.get(
                "text", ""
            ).strip().upper()

            if name and name not in characters:

                characters.append(name)

    return characters


def normalize_direction(raw_direction):

    if not isinstance(raw_direction, dict):

        raise ValueError(
            "Director response must be a JSON object."
        )

    normalized = {}

    for key, value in raw_direction.items():

        clean_key = str(key).strip().lower()

        clean_key = clean_key.replace(
            " ", "_"
        ).replace("-", "_")

        normalized[clean_key] = value

    direction = {}
    missing_fields = []

    for field in DIRECTION_FIELDS:

        value = normalize_direction_value(
            normalized.get(field)
        )

        if not value:

            missing_fields.append(field)

        direction[field] = value

    return direction, missing_fields


async def generate_scene_direction(
    project,
    vision,
    scene,
    story_bible=None,
    previous_direction=None,
    next_scene=None,
    mode="professional"
):

    scene_number = scene["scene_number"]

    characters = get_scene_characters(scene)

    story_bible = story_bible or {}

    character_profiles = [
        character
        for character in story_bible.get(
            "characters", []
        )
        if isinstance(character, dict)
        and str(
            character.get("name", "")
        ).upper() in characters
    ]

    quick_mode = mode == "quick"

    structure = {
        field: "Scene-specific direction"
        for field in DIRECTION_FIELDS
    }

    role = """
You are CineCrew's professional film director.

Provide practical, scene-specific creative direction.

Preserve the approved screenplay, characters,
dialogue and story events.

Return valid JSON only.
"""

    length_instruction = (
        "Write one concise sentence per field."
        if quick_mode
        else "Write two or three practical sentences per field."
    )

    next_scene_context = {}

    if next_scene:

        next_scene_context = {
            "heading": next_scene.get("heading", ""),
            "title": next_scene.get("title", ""),
            "summary": next_scene.get(
                "continuity_summary", ""
            )
        }

    previous_context = {}

    if isinstance(previous_direction, dict):

        previous_context = {
            "closing_beat": previous_direction.get(
                "closing_beat", ""
            ),
            "continuity_notes": previous_direction.get(
                "continuity_notes", ""
            ),
            "costumes": previous_direction.get(
                "costumes", ""
            ),
            "emotional_tone": previous_direction.get(
                "emotional_tone", ""
            )
        }

    prompt = f"""
FILM

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}

CREATIVE VISION

{compact_json(vision, ensure_ascii=False)}

CHARACTERS

{compact_json(character_profiles, ensure_ascii=False)}

PREVIOUS CONTINUITY

{compact_json(previous_context, ensure_ascii=False)}

CURRENT SCENE

Scene: {scene_number}
Heading: {scene['heading']}
Duration: {scene['estimated_duration']} seconds

APPROVED SCREENPLAY

{screenplay_to_text(scene)}

NEXT SCENE

{compact_json(next_scene_context, ensure_ascii=False)}

TASK

Create a practical director's treatment for
this specific scene.

Blocking means actor positioning, movement,
entrances, exits and physical interaction.

Guide actors on emotion, expression,
body language and dialogue delivery.

Describe appropriate costumes, makeup,
hairstyles, props and set decoration.

Provide visual, lighting, sound, editing,
rehearsal and continuity guidance.

Respect the production budget.

Do not rewrite dialogue.
Do not invent new story events.
Do not create a technical shot list.

{length_instruction}

Return a single JSON object.

Every value must be a non-empty string.

Do not return arrays or nested objects.

If a field is not applicable, explain why
in a short sentence.

Use these exact keys:

{compact_json(structure, ensure_ascii=False)}
"""

    collected_direction = {}
    last_error = ""

    for attempt in range(2):

        try:

            print(
                f"\n[DIRECTOR] Scene {scene_number} "
                f"| Attempt {attempt + 1}/2",
                flush=True
            )

            active_prompt = prompt

            if collected_direction:

                missing = [
                    field
                    for field in DIRECTION_FIELDS
                    if not collected_direction.get(field)
                ]

                missing_structure = {
                    field: "Practical direction"
                    for field in missing
                }

                active_prompt += f"""

Some fields were already generated successfully.

Return ONLY these missing fields:

{compact_json(missing_structure)}

Do not repeat completed fields.
"""

            elif last_error:

                active_prompt += f"""

Previous response error:

{last_error}

Correct the response.
Return complete valid JSON.
"""

            response = await generate_response(
                role,
                active_prompt,
                max_tokens=1100 if quick_mode else 2200,
                json_mode=True,
                context_size=8192,
                timeout=600,
                detailed=True
            )

            raw_direction = parse_ai_json(response)

            direction, missing_fields = normalize_direction(
                raw_direction
            )

            for field, value in direction.items():

                if value:

                    collected_direction[field] = value

            missing_fields = [
                field
                for field in DIRECTION_FIELDS
                if not collected_direction.get(field)
            ]

            print(
                f"[DIRECTOR] Valid fields: "
                f"{len(collected_direction)}"
                f"/{len(DIRECTION_FIELDS)}",
                flush=True
            )

            if not missing_fields:

                break

            last_error = (
                "Missing direction fields: "
                + ", ".join(missing_fields)
            )

            print(
                f"[DIRECTOR] {last_error}",
                flush=True
            )

        except (ValueError, TypeError) as exc:

            last_error = str(exc)

            print(
                f"[DIRECTOR] Validation error: "
                f"{last_error}",
                flush=True
            )

    if not collected_direction:

        raise ValueError(
            f"Direction failed for scene "
            f"{scene_number}: {last_error}"
        )

    missing_fields = [
        field
        for field in DIRECTION_FIELDS
        if not collected_direction.get(field)
    ]

    if missing_fields:

        print(
            "[DIRECTOR] Incomplete treatment. "
            "Missing fields require manual review: "
            + ", ".join(missing_fields),
            flush=True
        )

    direction = {}

    for field in DIRECTION_FIELDS:

        direction[field] = collected_direction.get(
            field,
            "Not generated. Director's input required."
        )

    direction.update({
        "scene_number": scene_number,
        "scene_id": scene.get("id"),
        "heading": scene["heading"],
        "title": scene.get(
            "title",
            f"Scene {scene_number}"
        ),
        "characters": characters,
        "estimated_duration": scene[
            "estimated_duration"
        ],
        "source_scene_version": scene.get(
            "version", 1
        ),
        "version": 1,
        "generation_mode": mode,
        "quality_warnings": [
            f"Manual review required: {field}"
            for field in missing_fields
        ]
    })

    print(
        f"[DIRECTOR] Scene {scene_number} completed "
        f"with {len(missing_fields)} missing fields.",
        flush=True
    )

    return direction
