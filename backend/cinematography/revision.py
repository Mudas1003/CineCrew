
import json

from core.department_context import compact_json

from core.llm import generate_response
from screenplay.utils import parse_ai_json
from cinematography.shotlist import normalize_text


EDITABLE_FIELDS = [
    "shot_size",
    "camera",
    "style",
    "characters",
    "props",
    "action",
    "blocking"
]


async def revise_shot(
    project,
    scene,
    shot,
    direction,
    feedback,
    previous_shot=None,
    next_shot=None
):

    structure = {
        field: shot.get(field, "")
        for field in EDITABLE_FIELDS
    }

    role = """
You are CineCrew's professional cinematographer.

Revise one individual shot according to the
filmmaker's creative feedback.

Preserve the approved screenplay, dialogue,
characters and director's creative vision.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}

SCREENPLAY SCENE

{compact_json(scene, ensure_ascii=False)}

DIRECTOR'S INSTRUCTIONS

{compact_json(direction, ensure_ascii=False)}

PREVIOUS SHOT

{compact_json(previous_shot or {}, ensure_ascii=False)}

CURRENT SHOT

{compact_json(shot, ensure_ascii=False)}

NEXT SHOT

{compact_json(next_shot or {}, ensure_ascii=False)}

FILMMAKER'S REVISION REQUEST

{feedback}

RULES

- Revise only the current shot.
- Preserve fields unaffected by the feedback.
- Maintain visual and spatial continuity.
- Do not invent or rewrite dialogue.
- Preserve screenplay events.
- Keep camera movements achievable.
- Return concise, specific instructions.
- Return valid JSON only.

OUTPUT STRUCTURE

{compact_json(structure, indent=2, ensure_ascii=False)}
"""

    error = ""

    for attempt in range(2):

        try:

            print(
                f"[CINEMATOGRAPHY] Revising shot "
                f"{shot['shot_number']}, "
                f"attempt {attempt + 1}",
                flush=True
            )

            response = await generate_response(
                role,
                prompt + (
                    f"\nCorrect this error: {error}"
                    if error else ""
                ),
                max_tokens=1000,
                json_mode=True,
                context_size=8192,
                timeout=600,
                detailed=True, task="shot_revision"
            )

            data = parse_ai_json(response)

            result = {}

            for field in EDITABLE_FIELDS:

                value = normalize_text(
                    data.get(field)
                )

                if not value:

                    if field in {"characters", "props"}:
                        value = "—"

                    else:
                        raise ValueError(
                            f"Missing field: {field}"
                        )

                result[field] = value

            return result

        except ValueError as exc:

            error = str(exc)

    raise ValueError(
        f"Shot revision failed: {error}"
    )
