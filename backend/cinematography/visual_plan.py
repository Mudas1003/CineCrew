import json

from core.department_context import compact_json

from core.llm import generate_response
from screenplay.utils import parse_ai_json
from cinematography.shotlist import normalize_text


VISUAL_FIELDS = [
    "visual_philosophy",
    "aspect_ratio",
    "camera_strategy",
    "resolution",
    "frame_rate",
    "shutter_strategy",
    "lens_strategy",
    "depth_of_field",
    "composition",
    "camera_movement",
    "colour_palette",
    "contrast",
    "lighting_strategy",
    "colour_temperature",
    "exposure_strategy",
    "colour_grading",
    "equipment_strategy",
    "budget_considerations"
]


SCENE_TECHNICAL_FIELDS = [
    "camera_setup",
    "lens_selection",
    "aperture_strategy",
    "camera_support",
    "key_light",
    "fill_light",
    "back_light",
    "practical_lights",
    "natural_light",
    "colour_temperature",
    "exposure_notes",
    "lighting_placement",
    "equipment_required",
    "continuity_notes",
    "low_budget_alternatives"
]


def validate_plan(data, fields):

    if not isinstance(data, dict):
        raise ValueError("Invalid technical plan.")

    result = {}

    for field in fields:

        value = normalize_text(
            data.get(field)
        )

        if not value:

            raise ValueError(
                f"Missing technical field: {field}"
            )

        result[field] = value

    return result


async def generate_visual_plan(
    project,
    vision,
    story_bible=None,
    mode="professional"
):

    story_bible = story_bible or {}

    story_context = {
        "logline": story_bible.get("logline", ""),
        "synopsis": story_bible.get("synopsis", ""),
        "tone": story_bible.get("tone", ""),
        "locations": story_bible.get("locations", [])
    }

    structure = {
        field: "Specific practical recommendation"
        for field in VISUAL_FIELDS
    }

    role = """
You are CineCrew's professional director
of photography.

Develop a consistent cinematic visual identity
for independent Indian films.

Prioritise storytelling, practical equipment,
natural lighting and affordable production.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}
Runtime: {project.get('runtime', 0)} minutes

STORY

{compact_json(story_context, ensure_ascii=False)}

APPROVED DIRECTOR'S VISION

{compact_json(vision, ensure_ascii=False)}

TASK

Develop the overall cinematography plan
for the complete production.

Include:

- Camera and recording strategy.
- Aspect ratio and composition.
- Frame rate and shutter recommendations.
- Lens and depth of field strategy.
- Camera movement philosophy.
- Colour palette and contrast.
- Practical lighting approach.
- Exposure and colour temperature.
- Post-production colour grading.
- Affordable equipment strategy.

RULES

1. Preserve the director's creative vision.
2. Respect the production budget.
3. Prefer available equipment and rentals.
4. Do not invent equipment availability.
5. Do not invent rental prices.
6. Treat camera settings as recommendations.
7. Avoid unnecessary expensive equipment.
8. Keep every field concise and practical.
9. Return valid JSON only.
10. Every field must contain non-empty text.

OUTPUT STRUCTURE

{compact_json(structure, indent=2)}
"""

    error = ""

    for attempt in range(2):

        try:

            print(
                f"[CINEMATOGRAPHY] Visual plan "
                f"attempt {attempt + 1}",
                flush=True
            )

            response = await generate_response(
                role,
                prompt + (
                    f"\nCorrect this error: {error}"
                    if error else ""
                ),
                max_tokens=1400 if mode == "quick" else 2200,
                json_mode=True,
                context_size=4096,
                timeout=600,
                detailed=True
            )

            data = parse_ai_json(response)

            result = validate_plan(
                data,
                VISUAL_FIELDS
            )

            result["generation_mode"] = mode
            result["version"] = 1

            print(
                "[CINEMATOGRAPHY] Visual plan completed.",
                flush=True
            )

            return result

        except ValueError as exc:

            error = str(exc)

            print(
                f"[VISUAL PLAN ERROR] {error}",
                flush=True
            )

    raise ValueError(
        f"Visual plan generation failed: {error}"
    )


async def generate_scene_technical_plan(
    project,
    scene,
    direction,
    visual_plan,
    shotlist,
    mode="professional"
):

    scene_number = scene["scene_number"]

    shots = [
        {
            "shot_number": shot["shot_number"],
            "shot_size": shot["shot_size"],
            "camera": shot["camera"],
            "style": shot["style"],
            "action": shot["action"],
            "blocking": shot["blocking"]
        }
        for shot in shotlist.get("shots", [])
    ]

    structure = {
        field: "Specific scene-level instruction"
        for field in SCENE_TECHNICAL_FIELDS
    }

    role = """
You are CineCrew's professional cinematographer
and lighting designer.

Translate the approved creative direction
and shot list into an achievable technical
shooting plan.

Work within the filmmaker's budget.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Budget: INR {project['budget']}

CURRENT SCENE

Scene: {scene_number}
Heading: {scene['heading']}
Duration: {scene.get('estimated_duration', 0)} seconds

DIRECTOR'S SCENE DIRECTION

{compact_json(direction, ensure_ascii=False)}

OVERALL VISUAL PLAN

{compact_json(visual_plan, ensure_ascii=False)}

SHOT LIST

{compact_json(shots, ensure_ascii=False)}

TASK

Create a practical technical plan
for shooting this particular scene.

Explain:

- Camera setup and support.
- Suitable focal lengths and aperture.
- Key, fill and back lighting.
- Natural and practical light sources.
- Light placement relative to actors.
- Colour temperature and exposure.
- Equipment required.
- Continuity between shots.
- Affordable equipment alternatives.

RULES

1. Preserve the approved shot list.
2. Do not rewrite screenplay dialogue.
3. Match the director's intended atmosphere.
4. Explain actual light placement.
5. Avoid unnecessary equipment.
6. Do not invent exact equipment prices.
7. Recommend settings rather than guarantees.
8. For unnecessary lighting equipment,
   explain why it is not required.
9. Every field must contain non-empty text.
10. Return valid JSON only.

OUTPUT STRUCTURE

{compact_json(structure, indent=2)}
"""

    error = ""

    for attempt in range(2):

        try:

            print(
                f"[CINEMATOGRAPHY] Technical plan "
                f"for scene {scene_number}, "
                f"attempt {attempt + 1}",
                flush=True
            )

            response = await generate_response(
                role,
                prompt + (
                    f"\nCorrect this error: {error}"
                    if error else ""
                ),
                max_tokens=1400 if mode == "quick" else 2200,
                json_mode=True,
                context_size=8192,
                timeout=600,
                detailed=True
            )

            data = parse_ai_json(response)

            result = validate_plan(
                data,
                SCENE_TECHNICAL_FIELDS
            )

            result.update({
                "scene_number": scene_number,
                "scene_id": scene.get("id"),
                "heading": scene["heading"],
                "title": scene.get(
                    "title",
                    f"Scene {scene_number}"
                ),
                "source_scene_version": scene.get(
                    "version", 1
                ),
                "generation_mode": mode,
                "version": 1
            })

            print(
                f"[CINEMATOGRAPHY] Scene {scene_number} "
                "technical plan completed.",
                flush=True
            )

            return result

        except ValueError as exc:

            error = str(exc)

            print(
                f"[TECHNICAL PLAN ERROR] {error}",
                flush=True
            )

    raise ValueError(
        f"Technical plan failed for scene "
        f"{scene_number}: {error}"
    )