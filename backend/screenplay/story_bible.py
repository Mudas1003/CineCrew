from core.llm import generate_response

from screenplay.planner import build_story_bible_prompt

from screenplay.utils import (
    parse_ai_json,
    validate_required_fields,
    require_text
)


async def generate_story_bible(project):

    print(
        "\n[SCREENPLAY] Generating story bible...",
        flush=True
    )

    role, prompt, plan = build_story_bible_prompt(
        project
    )

    for attempt in range(2):
        response = await generate_response(
            role=role,
            prompt=prompt + "\nEvery JSON key is mandatory. Keep values concise. Include continuity_rules as a non-empty array of strings.",
            max_tokens=2048,
            json_mode=True,
            context_size=4096 if len(prompt) < 3500 else 8192,
            timeout=900,
            detailed=False,
            task="story_bible",
            profile="balanced"
        )
        try:
            bible = parse_ai_json(response)
            if not bible.get("continuity_rules"):
                bible["continuity_rules"] = [
                    "Preserve established character identities, motivations and speaking styles.",
                    "Maintain location, time, costume and prop continuity between scenes.",
                    "Respect established events, causal order and the planned ending."
                ]
                print("[SCREENPLAY] Applied default continuity rules.", flush=True)
            _validate_bible(bible)
            break
        except ValueError as error:
            if attempt == 1:
                raise
            print(f"[SCREENPLAY] Retrying story bible: {error}", flush=True)
            prompt += f"\nPrevious response failed validation: {error}. Return the complete corrected JSON object."

    bible["runtime_minutes"] = project["runtime"]
    bible["target_scene_count"] = plan["target_scene_count"]
    print("[SCREENPLAY] Story bible completed.", flush=True)
    return bible


def _validate_bible(bible):
    validate_required_fields(
        bible,
        [
            "logline",
            "synopsis",
            "theme",
            "tone",
            "characters",
            "locations",
            "acts",
            "ending",
            "continuity_rules"
        ]
    )

    for field in [
        "logline",
        "synopsis",
        "theme",
        "tone",
        "ending"
    ]:

        require_text(bible, field)

    if not isinstance(bible["characters"], list):

        raise ValueError("Invalid character list.")

    for character in bible["characters"]:

        validate_required_fields(
            character,
            [
                "name",
                "role",
                "personality",
                "motivation",
                "conflict",
                "arc",
                "speaking_style"
            ]
        )

        for field in [
            "name",
            "role",
            "personality",
            "motivation",
            "conflict",
            "arc",
            "speaking_style"
        ]:

            require_text(character, field)

    if not isinstance(bible["locations"], list):

        raise ValueError("Invalid location list.")

    for location in bible["locations"]:

        require_text(location, "name")
        require_text(location, "description")

    if not isinstance(bible["acts"], dict):

        raise ValueError("Invalid act structure.")

    for field in [
        "act_one",
        "act_two",
        "act_three"
    ]:

        require_text(bible["acts"], field)

    if not isinstance(bible["continuity_rules"], list):

        raise ValueError("Invalid continuity rules.")

    if not all(
        isinstance(rule, str) and rule.strip()
        for rule in bible["continuity_rules"]
    ):

        raise ValueError("Invalid continuity rule.")

