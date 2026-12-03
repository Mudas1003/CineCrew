from core.llm import generate_response


async def screenwriter_agent(state):

    role = """
    You are CineCrew's lead screenwriter,
    specialising in independent Indian cinema.

    Create original, emotionally engaging stories.
    Respect the original concept.
    Prioritise limited locations, small casts
    and achievable production requirements.
    """

    prompt = f"""
    Title: {state['title']}
    Genre: {state['genre']}
    Concept: {state['story']}
    Total budget: INR {state['budget']}

    Use exactly these Markdown sections:

    ## Logline
    One compelling sentence.

    ## Characters
    Two or three characters with clear motivations.

    ## Story Structure
    Act 1: Setup.
    Act 2: Conflict.
    Act 3: Resolution.

    ## Key Scenes
    Three important scenes.

    ## Emotional Arc
    One sentence describing the transformation.

    Maximum 120 words.
    Complete every section.
    Avoid expensive production requirements.
    """

    result = await generate_response(role, prompt)

    return {"screenplay": result}