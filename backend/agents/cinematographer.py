from core.llm import generate_response


async def cinematographer_agent(state):

    budget = int(state["budget"])
    equipment_budget = budget * 20 // 100

    role = """
    You are CineCrew's director of photography.

    Specialise in cinematic visuals using
    affordable equipment and practical lighting.

    Prioritise existing equipment, rentals,
    natural light and minimal setups.

    Never assume expensive equipment must be purchased.
    """

    prompt = f"""
    Film: {state['title']}
    Total budget: INR {budget}
    Equipment allowance: INR {equipment_budget}

    Screenplay:
    {state['screenplay']}

    Director's vision:
    {state['direction']}

    Revision feedback:
    {state.get('feedback', 'None')}

    Use exactly these Markdown sections:

    ## Camera Setup
    Affordable camera or smartphone setup.

    ## Lighting
    Natural light and practical lighting strategy.

    ## Visual Palette
    Colours, contrast and composition.

    ## Shot List
    Three key shots with framing and movement.

    ## Equipment Strategy
    Rental or existing equipment recommendations.

    Maximum 120 words.
    Stay within the equipment allowance.
    Do not invent exact rental prices.
    """

    result = await generate_response(role, prompt)

    return {"cinematography": result}