import json
import math
import re
from screenplay.runtime_review import runtime_review

from fastapi import HTTPException

from core.llm import generate_response

from screenplay.utils import parse_ai_json
from screenplay.dialogue_language import dialogue_guidance, assess_dialogue

from screenplay.writer import (
    validate_screenplay_scene,
    get_scene_requirements
)

from screenplay.storage import (
    get_project_data,
    get_screenplay,
    get_screenplay_version,
    save_scene_revision
)


def revision_requirements(original, outline, baseline=None):
    purpose = " ".join(str(outline.get(k, "")) for k in ("summary", "objective", "emotional_beat")).lower()
    style = "visual" if re.search(r"\b(?:silent scene|without dialogue|no dialogue|wordless|silent montage)\b", purpose) else "dialogue" if re.search(r"\b(?:conversation|argument|interview|confession|dialogue-heavy)\b", purpose) else "balanced"
    req = get_scene_requirements(original["estimated_duration"], len(outline["characters"]), style)
    for scene in (original, baseline or original):
        blocks = scene["blocks"]
        words = sum(len(b["text"].split()) for b in blocks if b["type"] in {"action", "dialogue"})
        dialogues = sum(b["type"] == "dialogue" for b in blocks)
        req["minimum_words"] = max(req["minimum_words"], math.ceil(words * .9))
        if style != "visual":
            req["minimum_dialogues"] = max(req["minimum_dialogues"], math.ceil(dialogues * .8))
    return req


async def revise_screenplay_scene(
    project_id,
    scene_number,
    feedback
):

    project = get_project_data(project_id)

    screenplay = get_screenplay(project_id)

    scenes = screenplay["scenes"]

    index = next(
        (
            i for i, scene in enumerate(scenes)
            if scene["scene_number"] == scene_number
        ),
        None
    )

    if index is None:

        raise HTTPException(
            status_code=404,
            detail="Scene not found."
        )

    original_scene = scenes[index]

    scene_outline = next(
        scene
        for scene in screenplay["outline"]
        if scene["scene_number"] == scene_number
    )

    previous_scene = (
        scenes[index - 1]
        if index > 0
        else {}
    )

    next_scene = (
        scenes[index + 1]
        if index + 1 < len(scenes)
        else {}
    )

    def context(scene):

        if not scene:
            return {}

        return {
            "heading": scene["heading"],
            "summary": scene["continuity_summary"],
            "opening_blocks": scene["blocks"][:8],
            "ending_blocks": scene["blocks"][-12:]
        }

    baseline = original_scene
    if screenplay["version"] > 1:
        first = get_screenplay_version(project_id, 1)
        candidate = next((item for item in first["scenes"] if item["scene_number"] == scene_number), None)
        if candidate and candidate["heading"] == original_scene["heading"] and candidate["estimated_duration"] == original_scene["estimated_duration"]:
            baseline = candidate
    requirements = revision_requirements(original_scene, scene_outline, baseline)

    role = """
You are CineCrew's professional screenplay editor.

Revise only the selected scene according to the
filmmaker's feedback.

Preserve the established story, character identities,
location and narrative continuity.

Do not rewrite any other scene.

Return valid JSON only.
"""

    prompt = f"""
PRODUCTION:

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}

Screenplay language:
{project['screenplay_language']}

Dialogue language:
{project['dialogue_language']}

STORY BIBLE:
{json.dumps(
    screenplay["story_bible"],
    ensure_ascii=False
)}

ORIGINAL SCENE OUTLINE:
{json.dumps(
    scene_outline,
    ensure_ascii=False
)}

PREVIOUS SCENE CONTEXT:
{json.dumps(
    context(previous_scene),
    ensure_ascii=False
)}

NEXT SCENE CONTEXT:
{json.dumps(
    context(next_scene),
    ensure_ascii=False
)}

ORIGINAL SCENE:
{json.dumps(
    original_scene,
    ensure_ascii=False
)}

FILMMAKER'S REVISION INSTRUCTIONS:

{feedback}

REQUIREMENTS:

- Revise only Scene {scene_number}.
- Preserve its exact scene heading.
- Preserve the existing characters.
- Follow the filmmaker's revision instructions.
- Maintain continuity with surrounding scenes.
- Preserve the original target duration of {original_scene["estimated_duration"]} seconds.
- Develop meaningful new beats, not filler or repeated revelations.
- Use observable actions and natural dialogue. Do not shorten the scene.
- Treat surrounding scene events as established facts.
- Use the requested dialogue language.
- {dialogue_guidance(project["dialogue_language"])}
- Write complete dialogue and action.
- Do not return a summary.
- Minimum words: {requirements['minimum_words']}
- Minimum action blocks:
  {requirements['minimum_action_blocks']}
- Minimum dialogue blocks:
  {requirements['minimum_dialogues']}
- Minimum distinct speakers:
  {requirements['minimum_speakers']}

Return a JSON object containing:

"heading": Scene heading.

"blocks": Array of screenplay blocks.

Every block must contain "type" and "text".

Allowed types:

action
character
dialogue
parenthetical
camera
transition

"continuity_summary": Updated scene summary.

Return the complete revised scene only.
"""

    last_error = ""

    repair_source = None
    for attempt in range(1, 4):

        print(
            f"[REVISION] Scene {scene_number} "
            f"| Attempt {attempt}/3",
            flush=True
        )

        current_prompt = prompt

        if last_error:

            current_prompt += (
                "\nCorrect the previous error: "
                + last_error
            )

        try:

            response = await generate_response(
                role=role,
                prompt=current_prompt,
                max_tokens=2800,
                json_mode=True,
                context_size=8192,
                timeout=900,
                detailed=True,
                compact_mode=False,
                task="screenplay_revision",
                profile="professional"
            )

            revised_scene = parse_ai_json(
                response
            )

            repair_source = revised_scene
            revised_scene = validate_screenplay_scene(
                revised_scene,
                requirements=requirements,
                expected_heading=original_scene["heading"],
                allowed_characters=scene_outline["characters"]
            )

            revised_scene["title"] = original_scene[
                "title"
            ]

            revised_scene["estimated_duration"] = (
                original_scene["estimated_duration"]
            )

            if revised_scene["blocks"] == original_scene["blocks"]:

                raise ValueError(
                    "AI returned the original scene unchanged."
                )

            language_check = assess_dialogue(revised_scene, project["dialogue_language"])
            revised_scene.setdefault("quality_warnings", []).extend(language_check["warnings"])
            revised_scene.setdefault("quality_metrics", {})["dialogue_language_check"] = language_check
            for warning in language_check["warnings"]:
                print(f"[LANGUAGE WARNING] {warning}", flush=True)

            revised_scene["quality_metrics"]["runtime_review"] = runtime_review(revised_scene["blocks"], original_scene["estimated_duration"])
            revised_scene["quality_metrics"]["revision_requirements"] = requirements
            return save_scene_revision(
                project_id=project_id,
                scene_number=scene_number,
                revised_scene=revised_scene,
                feedback=feedback,
                expected_version=screenplay["version"]
            )

        except ValueError as error:

            last_error = str(error)

            print(
                f"[REVISION ERROR] {last_error}",
                flush=True
            )

    raise ValueError(
        f"Scene revision failed: {last_error}"
    )