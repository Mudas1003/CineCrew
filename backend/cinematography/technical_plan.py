
import json

from core.department_context import compact_json

from core.llm import generate_response
from screenplay.utils import parse_ai_json
from cinematography.shotlist import normalize_text


TECHNICAL_FIELDS = [
    "camera_setup",
    "lens_selection",
    "resolution",
    "frame_rate",
    "aspect_ratio",
    "color_profile",
    "camera_support",
    "lighting_strategy",
    "natural_light",
    "practical_lights",
    "color_palette",
    "exposure_strategy",
    "equipment_required",
    "equipment_rental",
    "budget_considerations",
    "continuity_notes",
    "safety_considerations"
]


async def generate_technical_plan(
    project,
    treatment,
    scenes
):

    structure = {
        field: "Specific practical instructions"
        for field in TECHNICAL_FIELDS
    }

    scene_summary = [
        {
            "scene_number": scene["scene_number"],
            "heading": scene["heading"],
            "total_shots": len(scene["shots"]),
            "camera_movements": list(dict.fromkeys(
                shot["camera"]
                for shot in scene["shots"]
            ))
        }
        for scene in scenes
    ]

    role = """
You are CineCrew's professional director of photography.

Develop achievable technical plans for independent
Indian film productions.

Prioritise affordable equipment, natural light,
practical lighting and rental equipment.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}
Runtime: {project['runtime']} minutes

DIRECTOR'S CREATIVE VISION

{compact_json(treatment.get('vision', {}), ensure_ascii=False)}

SHOT LIST SUMMARY

{compact_json(scene_summary, ensure_ascii=False)}

TASK

Create a practical cinematography technical plan.

Recommend suitable camera settings, lenses,
lighting equipment and camera support.

Respect the approved director's vision.
Name a primary camera and affordable alternative, sensor format and compatible lens mount.
Choose one aspect ratio. Specify shutter, white balance and exposure guidance appropriate to the recommended profile; avoid universal zebra targets.
Give estimated rental ranges in INR, explicitly unverified, and distinguish camera budget from total production budget.
Include lighting modifiers, power, stands and essential sound coordination.

Do not invent confirmed equipment availability
or exact rental prices.

Distinguish essential equipment from optional equipment.

Stay within the production's financial limitations.

Return valid JSON only.

Use exactly this structure:

{compact_json(structure, indent=2)}

Every field must contain meaningful information.
Keep individual fields concise and practical.
Explain tradeoffs and distinguish recommendations from confirmed resources.
Do not recommend unsafe electrical or rigging practices.
"""

    error = ""

    for attempt in range(2):

        try:

            response = await generate_response(
                role,
                prompt + (
                    f"\nCorrect this error: {error}"
                    if error else ""
                ),
                max_tokens=1800,
                json_mode=True,
                context_size=8192,
                timeout=900,
                detailed=True, task="technical_plan"
            )

            data = parse_ai_json(response)

            result = {}

            for field in TECHNICAL_FIELDS:

                value = normalize_text(
                    data.get(field)
                )

                if not value.strip():

                    raise ValueError(
                        f"Missing technical field: {field}"
                    )

                result[field] = value

            return result

        except ValueError as exc:

            error = str(exc)

            print(
                f"[TECHNICAL PLAN ERROR] {error}",
                flush=True
            )

    raise ValueError(
        f"Technical planning failed: {error}"
    )
