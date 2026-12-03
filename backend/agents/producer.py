from core.llm import generate_response


def calculate_budget(total_budget):

    total_budget = int(total_budget)

    if total_budget < 0:
        raise ValueError("Budget cannot be negative.")

    categories = {
        "Cast and crew": 30,
        "Camera and equipment": 20,
        "Locations and art direction": 10,
        "Food and transportation": 10,
        "Post-production": 15,
        "Marketing and distribution": 5,
        "Contingency": 10
    }

    breakdown = {}

    for category, percentage in categories.items():

        breakdown[category] = (
            total_budget * percentage // 100
        )

    difference = total_budget - sum(breakdown.values())

    breakdown["Contingency"] += difference

    return breakdown


def format_budget(breakdown):

    report = "## Estimated Budget Breakdown\n\n"

    report += "| Department | Allocation (INR) |\n"
    report += "|---|---:|\n"

    for category, amount in breakdown.items():

        report += f"| {category} | ₹{amount:,} |\n"

    total = sum(breakdown.values())

    report += f"| **Total** | **₹{total:,}** |\n"

    report += (
        "\n*Planning allocations only. "
        "Actual costs require verification.*\n"
    )

    return report


async def producer_agent(state):

    budget = int(state["budget"])

    breakdown = calculate_budget(budget)

    budget_report = format_budget(breakdown)

    role = """
    You are CineCrew's executive producer.

    Specialise in independent Indian filmmaking,
    resource management and production feasibility.

    Evaluate the creative team's recommendations.

    Identify expensive or unrealistic requirements.
    Do not generate a new financial breakdown.
    """

    prompt = f"""
    Film: {state['title']}
    Total budget: INR {budget}

    Screenplay:
    {state['screenplay']}

    Direction:
    {state['direction']}

    Cinematography:
    {state['cinematography']}

    Allocated resources:
    {breakdown}

    Start with exactly one status:
    APPROVED or REVISION_REQUIRED

    Then provide:

    ## Crew Requirements
    Essential crew members only.

    ## Shooting Schedule
    A practical short-film shooting plan.

    ## Locations
    Minimal accessible locations.

    ## Production Risks
    Two major risks and their solutions.

    ## Cost Saving
    Two practical recommendations.

    Maximum 120 words.
    Use INR only if mentioning money.
    Do not modify the allocated budget.
    """

    result = await generate_response(role, prompt)

    status = result.strip().splitlines()[0].strip() if result.strip() else ""

    needs_revision = status != "APPROVED"

    production_report = (
        budget_report
        + "\n\n"
        + result
    )

    return {
        "production": production_report,
        "needs_revision": needs_revision,
        "feedback": result if needs_revision else "",
        "revision_count": state.get("revision_count", 0) + 1
    }