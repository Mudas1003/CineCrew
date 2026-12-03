
import json

from core.department_context import compact_json

from core.llm import generate_response
from screenplay.utils import parse_ai_json


VISION_FIELDS = [
    "director_statement",
    "central_theme",
    "tone",
    "visual_style",
    "colour_palette",
    "performance_style",
    "production_design",
    "costume_style",
    "makeup_and_hair",
    "sound_design",
    "music_direction",
    "editing_style",
    "pacing",
    "creative_priorities",
    "budget_strategy"
]


async def generate_director_vision(
    project,
    screenplay,
    mode="professional"
):

    story_bible = screenplay.get(
        "story_bible", {}
    )

    outline = screenplay.get(
        "outline", []
    )

    scene_summaries = [
        {
            "scene_number": scene["scene_number"],
            "heading": scene["heading"],
            "summary": scene.get(
                "continuity_summary", ""
            )
        }
        for scene in screenplay["scenes"]
    ]

    role = """
You are CineCrew's professional film director.

Specialise in Indian independent cinema,
visual storytelling, realistic performances,
emotional depth and practical production design.

Translate the approved screenplay into a
consistent cinematic vision.

Do not rewrite the story or dialogue.
"""

    structure = {
        field: "Specific creative direction"
        for field in VISION_FIELDS
    }

    prompt = f"""
PRODUCTION DETAILS

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}
Runtime: {project['runtime']} minutes
Production type: {project['production_type']}

Original concept:
{project['story']}

Creative instructions:
{project.get('creative_instructions', '')}

APPROVED STORY BIBLE:
{compact_json(story_bible, ensure_ascii=False)}

SCENE OUTLINE:
{compact_json(outline, ensure_ascii=False)}

APPROVED SCENE SUMMARIES:
{compact_json(scene_summaries, ensure_ascii=False)}

Create the overall director's creative treatment.

Cover:

- Director's interpretation of the story
- Emotional themes
- Cinematic tone
- Visual identity and colour palette
- Actor performance approach
- Sets and locations
- Costume design
- Makeup and hairstyles
- Sound and background music
- Editing rhythm
- Budget-conscious creative decisions

Return only a valid JSON object.

Use exactly this structure:

{compact_json(structure, indent=2)}

Every field must contain non-empty text.
{ "Use one concise, actionable sentence per field." if mode == "quick" else "Use specific, actionable guidance per field." }
Give specific, practical instructions.
Preserve the approved screenplay.
Do not introduce new characters or plot events.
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
                max_tokens=1400 if mode == "quick" else 2400,
                json_mode=True,
                context_size=8192,
                timeout=900,
                detailed=True
            )

            vision = parse_ai_json(response)

            for field in VISION_FIELDS:

                value = vision.get(field)

                if not isinstance(value, str):

                    raise ValueError(
                        f"Invalid vision field: {field}"
                    )

                if not value.strip():

                    raise ValueError(
                        f"Empty vision field: {field}"
                    )

                vision[field] = value.strip()

            vision = {
                field: vision[field]
                for field in VISION_FIELDS
            }

            print(
                "[DIRECTOR] Creative vision completed.",
                flush=True
            )

            return vision

        except ValueError as exc:

            error = str(exc)

            print(
                f"[DIRECTOR] Vision attempt "
                f"{attempt + 1} failed: {error}",
                flush=True
            )

    raise ValueError(
        f"Director vision generation failed: {error}"
    )
