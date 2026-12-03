
import math


def calculate_screenplay_plan(runtime: int):

    if not isinstance(runtime, int) or not 1 <= runtime <= 300:
        raise ValueError(
            "Runtime must be between 1 and 300 minutes."
        )

    # Approximate average scene duration in minutes.
    average_scene_duration = 1.8

    target_scenes = max(
        1,
        math.ceil(runtime / average_scene_duration)
    )

    # Approximate three-act structure.
    if target_scenes < 3:

        act_one = 1
        act_two = target_scenes - 1
        act_three = 0

    else:

        act_one = max(
            1,
            round(target_scenes * 0.25)
        )

        act_three = max(
            1,
            round(target_scenes * 0.25)
        )

        act_two = (
            target_scenes - act_one - act_three
        )

    target_duration_seconds = runtime * 60

    base_duration, remainder = divmod(
        target_duration_seconds,
        target_scenes
    )

    scenes = []

    for index in range(target_scenes):

        scene_number = index + 1

        if scene_number <= act_one:

            act = 1
            purpose = "Setup and introduction"

        elif scene_number <= act_one + act_two:

            act = 2
            purpose = "Conflict and development"

        else:

            act = 3
            purpose = "Climax and resolution"

        duration = base_duration

        if index < remainder:
            duration += 1

        scenes.append({
            "scene_number": scene_number,
            "act": act,
            "purpose": purpose,
            "target_duration_seconds": duration
        })

    return {
        "runtime_minutes": runtime,
        "runtime_seconds": target_duration_seconds,
        "estimated_pages": runtime,
        "target_scene_count": target_scenes,

        "acts": [
            {
                "act": 1,
                "name": "Setup",
                "scene_count": act_one
            },
            {
                "act": 2,
                "name": "Confrontation",
                "scene_count": act_two
            },
            {
                "act": 3,
                "name": "Resolution",
                "scene_count": act_three
            }
        ],

        "scenes": scenes
    }


def build_story_bible_prompt(project):

    plan = calculate_screenplay_plan(
        project["runtime"]
    )

    role = """
    You are CineCrew's lead professional screenwriter,
    specialising in independent Indian cinema.

    Develop original, emotionally engaging stories.
    Respect the filmmaker's concept, language,
    budget and creative instructions.

    Maintain character consistency and narrative
    continuity throughout the production.

    Return valid JSON only.
    """

    prompt = f"""
    PRODUCTION DETAILS

    Title: {project['title']}
    Genre: {project['genre']}
    Concept: {project['story']}
    Budget: INR {project['budget']}
    Target runtime: {project['runtime']} minutes
    Production type: {project['production_type']}
    Screenplay language: {project['screenplay_language']}
    Dialogue language: {project['dialogue_language']}

    Creative instructions:
    {project.get('creative_instructions', '')}

    Develop the story bible for a complete film.

    The approximate target scene count is
    {plan['target_scene_count']}.

    Return a JSON object with this structure:

    {{
        "logline": "One compelling sentence",
        "synopsis": "Complete story including ending",
        "theme": "Central theme",
        "tone": "Emotional and cinematic tone",
        "characters": [
            {{
                "name": "Character name",
                "role": "Narrative role",
                "personality": "Personality",
                "motivation": "Motivation",
                "conflict": "Internal or external conflict",
                "arc": "Character transformation",
                "speaking_style": "Dialogue style"
            }}
        ],
        "locations": [
            {{
                "name": "Location name",
                "description": "Location description"
            }}
        ],
        "acts": {{
            "act_one": "Setup",
            "act_two": "Conflict and development",
            "act_three": "Climax and resolution"
        }},
        "ending": "Detailed ending",
        "continuity_rules": [
            "Important narrative continuity rule"
        ]
    }}

    Keep the production achievable within the
    provided budget.

    Do not write the complete screenplay yet.
    Develop the narrative foundation first.
    """

    return role, prompt, plan
