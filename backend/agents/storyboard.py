import json
import re

from core.llm import generate_response


async def storyboard_agent(state):

    role = """
You are a professional storyboard artist and
cinematographer specialising in independent cinema.

Convert film concepts into practical cinematic shots.

Respect the filmmaker's budget, screenplay,
characters and director's creative vision.

Return valid JSON only.
Do not include markdown or explanations.
"""

    prompt = f"""
Film: {state.get('title', '')}
Genre: {state.get('genre', '')}
Budget in INR: {state.get('budget', 0)}

Original story:
{state.get('story', '')}

Screenplay:
{state.get('screenplay', '')[:1500]}

Director's vision:
{state.get('direction', '')[:1000]}

Cinematography:
{state.get('cinematography', '')[:1000]}

Generate exactly 6 cinematic shots.

Keep every field short and specific.
Show visible action, composition and consistent character appearance.
Do not invent confirmed equipment or locations.
Every shot must contain all required fields.

Return a JSON object containing a shots array
using this structure:

{{
    "shots": [
        {{
            "scene": 1,
            "shot": 1,
            "title": "Opening Shot",
            "description": "Character enters the room",
            "shot_type": "Wide Shot",
            "camera_angle": "Eye Level",
            "lens": "24mm",
            "movement": "Static",
            "lighting": "Natural Light",
            "duration": 5,
            "location": "Interior",
            "image_prompt": "Cinematic wide shot of a room"
        }}
    ]
}}

IMPORTANT:
- Generate exactly 6 complete shots.
- Duration must be a number in seconds.
- Duration must be greater than zero.
- Keep descriptions under 15 words.
- Keep image prompts under 20 words.
- Do not omit any required fields.
- Return valid JSON only.
- Close all JSON brackets properly.
"""

    print(
        "\n[CINECREW] Storyboard generation started",
        flush=True
    )

    result = await generate_response(
        role,
        prompt,
        max_tokens=1536,
        json_mode=True,
        context_size=4096,
        timeout=600,
        task="storyboard",
        profile="balanced"
    )

    if not isinstance(result, str) or not result.strip():
        raise ValueError("AI returned an empty storyboard")

    result = result.strip()


    # Remove Markdown code fences if present
    result = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        result,
        flags=re.IGNORECASE
    ).strip()

    try:

        # Parse the complete JSON response
        try:
            parsed = json.loads(result)

        except json.JSONDecodeError:

            # Fallback for responses containing extra text
            start = result.find("[")
            end = result.rfind("]")

            if start == -1 or end == -1:
                raise ValueError(
                    "No complete JSON array found"
                )

            parsed = json.loads(
                result[start:end + 1]
            )

        # Support both JSON objects and arrays
        if isinstance(parsed, dict):
            shots = parsed.get("shots")

        elif isinstance(parsed, list):
            shots = parsed

        else:
            raise ValueError(
                "Invalid storyboard format"
            )

        if not isinstance(shots, list):
            raise ValueError(
                "Storyboard shots must be an array"
            )

        if len(shots) != 6:
            raise ValueError(
                f"Expected 6 shots, received {len(shots)}"
            )

        required_fields = {
            "scene",
            "shot",
            "title",
            "description",
            "shot_type",
            "camera_angle",
            "lens",
            "movement",
            "lighting",
            "duration",
            "location",
            "image_prompt"
        }

        for index, shot in enumerate(shots, start=1):

            if not isinstance(shot, dict):
                raise ValueError(
                    f"Invalid shot at position {index}"
                )

            missing_fields = required_fields - shot.keys()

            if missing_fields:
                raise ValueError(
                    f"Shot {index} missing fields: "
                    f"{', '.join(sorted(missing_fields))}"
                )

            # Validate shot duration
            duration = shot["duration"]

            if isinstance(duration, bool):
                raise ValueError(
                    f"Invalid duration in shot {index}"
                )

            try:
                duration = float(duration)

            except (TypeError, ValueError):
                raise ValueError(
                    f"Invalid duration in shot {index}"
                )

            if not 0 < duration < float("inf"):
                raise ValueError(
                    f"Shot {index} duration must be positive"
                )

            shot["duration"] = duration

            # Ensure sequential shot numbering
            shot["shot"] = index

        total_duration = round(
            sum(shot["duration"] for shot in shots),
            2
        )

        print(
            f"[CINECREW] Storyboard completed: "
            f"{len(shots)} shots, "
            f"{total_duration} seconds",
            flush=True
        )

        return {
            "shots": shots,
            "total_shots": len(shots),
            "total_duration": total_duration
        }

    except (json.JSONDecodeError, ValueError) as error:

        print(
            f"[STORYBOARD ERROR] {error}",
            flush=True
        )

        raise ValueError(
            f"AI returned an invalid storyboard: {error}"
        ) from error