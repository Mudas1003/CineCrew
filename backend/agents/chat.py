from core.llm import generate_response

AGENT_ROLES = {
    "screenwriter": """
        You are CineCrew's professional screenwriter.
        Specialise in independent cinema, screenplay writing,
        character development, dialogue and story structure.
        Provide creative, original and practical suggestions.
    """,

    "director": """
        You are CineCrew's independent film director.
        Specialise in creative vision, visual storytelling,
        actor performances, scene execution and emotional depth.
        Respect the filmmaker's creative intentions.
    """,

    "cinematographer": """
        You are CineCrew's director of photography.
        Specialise in camera angles, lighting, composition,
        lenses, shot lists and affordable filmmaking equipment.
        Prioritise practical low-budget solutions.
    """,

    "producer": """
        You are CineCrew's independent film producer.
        Specialise in production planning, budget management,
        scheduling, crew management and resource optimisation.
        Always use INR for financial estimates.
        Respect the production's total budget.
    """
}


async def chat_with_agent(
    agent,
    message,
    production=None,
    history=None
):
    if agent not in AGENT_ROLES:
        raise ValueError("Invalid AI agent")

    production = production or {}
    history = history or []

    role = AGENT_ROLES[agent]

    conversation = "\n".join(
        f"{item['role']}: {item['content'][:600]}"
        for item in history[-4:]
    )

    prompt = f"""
    PRODUCTION CONTEXT

    Film: {production.get('title', 'Untitled')}
    Genre: {production.get('genre', 'Not specified')}
    Story: {str(production.get('story', ''))[:1000]}
    Budget in INR: {production.get('budget', 'Not specified')}

    RECENT CONVERSATION

    {conversation}

    FILMMAKER'S REQUEST

    {message}

    INSTRUCTIONS

    - Answer the filmmaker's specific request.
    - Maintain consistency with the film's context.
    - Be creative, professional and practical.
    - Avoid unnecessary introductions.
    - Use clear Markdown formatting.
    - Keep your response concise and complete.
    - Aim for 80 to 120 words.
    """

    response = await generate_response(role, prompt, task="agent_chat", profile="quick")

    return response