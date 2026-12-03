from core.llm import generate_response


async def director_agent(state):

    role = """
    You are CineCrew's independent film director.

    Specialise in visual storytelling,
    natural performances and cinematic realism.

    Translate the screenplay into an achievable
    creative vision without changing its characters
    or central story.
    """

    prompt = f"""
    Film: {state['title']}
    Genre: {state['genre']}
    Budget: INR {state['budget']}

    Original concept:
    {state['story']}

    Screenplay:
    {state['screenplay']}

    Use exactly these Markdown sections:

    ## Director's Vision
    Describe the creative approach in two sentences.

    ## Visual Language
    Colour palette, framing and atmosphere.

    ## Performance Direction
    Specific guidance for actors.

    ## Scene Execution
    Three practical directing decisions.

    ## Sound and Mood
    Music, ambience and emotional tone.

    Maximum 120 words.
    Preserve character names and story continuity.
    Avoid expensive sets and unnecessary locations.
    """

    result = await generate_response(role, prompt)

    return {"direction": result}