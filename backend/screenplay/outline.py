import json

from core.llm import generate_response

from screenplay.planner import calculate_screenplay_plan

from screenplay.utils import (
    parse_ai_json,
    validate_required_fields,
    require_text
)


async def generate_scene_outline(project, story_bible):

    plan = calculate_screenplay_plan(
        project["runtime"]
    )

    planned_scenes = plan["scenes"]

    all_scenes = []

    batch_size = 4

    role = """
You are CineCrew's professional screenplay planner.

Create connected cinematic scenes that develop
the story naturally.

Respect the established characters, story ending,
budget and continuity rules.

Return valid JSON only.
"""

    for start in range(
        0,
        len(planned_scenes),
        batch_size
    ):

        batch = planned_scenes[
            start:start + batch_size
        ]

        previous_scenes = [
            {
                "scene_number": scene["scene_number"],
                "summary": scene["summary"],
                "ending_beat": scene["ending_beat"]
            }
            for scene in all_scenes[-4:]
        ]

        prompt = f"""
FILM TITLE:
{project['title']}

GENRE:
{project['genre']}

TARGET RUNTIME:
{project['runtime']} minutes

SCREENPLAY LANGUAGE:
{project['screenplay_language']}

STORY BIBLE:
{json.dumps(story_bible, ensure_ascii=False)}

PREVIOUS SCENES:
{json.dumps(previous_scenes, ensure_ascii=False)}

SCENES TO PLAN:
{json.dumps(batch, ensure_ascii=False)}

TOTAL SCENES IN FILM:
{plan['target_scene_count']}

Generate exactly {len(batch)} scene outlines.

Follow the provided scene numbers and act structure.
The final scene must resolve the main story.

Return this JSON structure:

{{
    "scenes": [
        {{
            "scene_number": 1,
            "heading": "INT. LOCATION - DAY",
            "title": "Short scene title",
            "characters": ["Character name"],
            "summary": "What happens in this scene",
            "objective": "Narrative purpose",
            "conflict": "Dramatic conflict",
            "emotional_beat": "Emotional development",
            "ending_beat": "How the scene ends"
        }}
    ]
}}

Use professional INT. or EXT. scene headings.
Maintain continuity with the previous scenes.
Do not write complete dialogues yet.

MANDATORY CONTINUITY RULES:

- The scene heading must match the actual location
  described in the scene summary.
- Characters must have meaningful interactions.
- Do not repeat the same narrative event.
- Every scene must advance the story.
- The final scene must deliver the ending
  established in the story bible.
- Resolve the central dramatic conflict.
- Maintain consistent character roles.
- Include the important characters required
  to complete each scene.
"""

        print(
            f"[SCREENPLAY] Planning scenes "
            f"{batch[0]['scene_number']} to "
            f"{batch[-1]['scene_number']}",
            flush=True
        )

        response = await generate_response(
            role=role,
            prompt=prompt,
            max_tokens=1800,
            json_mode=True,
            context_size=8192,
            timeout=900,
            detailed=True
        )

        result = parse_ai_json(response)

        scenes = result.get("scenes")

        if not isinstance(scenes, list):

            raise ValueError(
                "AI returned an invalid scene outline."
            )

        if len(scenes) != len(batch):

            raise ValueError(
                "AI returned an incorrect number of scenes."
            )

        for scene, planned in zip(scenes, batch):

            validate_required_fields(
                scene,
                [
                    "scene_number",
                    "heading",
                    "title",
                    "characters",
                    "summary",
                    "objective",
                    "conflict",
                    "emotional_beat",
                    "ending_beat"
                ]
            )

            for field in [
                "heading",
                "title",
                "summary",
                "objective",
                "conflict",
                "emotional_beat",
                "ending_beat"
            ]:

                require_text(scene, field)

            if not isinstance(scene["characters"], list):

                raise ValueError("Invalid scene character list.")

            if scene["scene_number"] != planned["scene_number"]:

                raise ValueError("Unexpected scene number.")

            scene["act"] = planned["act"]

            scene["target_duration_seconds"] = planned[
                "target_duration_seconds"
            ]

            all_scenes.append(scene)

    print(
        f"[SCREENPLAY] Outline completed: "
        f"{len(all_scenes)} scenes.",
        flush=True
    )

    return all_scenes