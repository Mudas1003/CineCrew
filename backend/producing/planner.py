
import json
from decimal import Decimal, ROUND_HALF_UP

from core.llm import generate_response
from screenplay.utils import parse_ai_json


BUDGET_CATEGORIES = [
    "cast",
    "crew",
    "camera_equipment",
    "lighting_equipment",
    "sound_equipment",
    "locations",
    "art_and_props",
    "costumes_and_makeup",
    "transport",
    "food_and_catering",
    "post_production",
    "contingency"
]


def clean_text(value):

    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, list):
        return ", ".join(
            clean_text(item)
            for item in value
        )

    if isinstance(value, dict):
        return "; ".join(
            f"{key}: {clean_text(item)}"
            for key, item in value.items()
        )

    return str(value)


def to_paise(amount):

    return int(
        (Decimal(str(amount)) * 100).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )
    )


def build_production_breakdown(context):

    screenplay = context["screenplay"]
    treatment = context["treatment"]
    cinematography = context["cinematography"]

    direction_map = {
        scene["scene_number"]: scene
        for scene in treatment["scenes"]
    }

    shotlist_map = {
        scene["scene_number"]: scene
        for scene in cinematography["scenes"]
    }

    breakdown = []

    for scene in screenplay["scenes"]:

        number = scene["scene_number"]

        direction = direction_map.get(number, {})
        shotlist = shotlist_map.get(number, {})

        characters = []
        actions = []
        props = []

        for block in scene.get("blocks", []):

            if block.get("type") == "character":

                name = clean_text(
                    block.get("text")
                ).upper()

                if name and name not in characters:
                    characters.append(name)

            if block.get("type") == "action":

                action = clean_text(
                    block.get("text")
                )

                if action:
                    actions.append(action)

        for shot in shotlist.get("shots", []):

            prop = clean_text(
                shot.get("props")
            )

            if prop.lower() not in {
                "", "-", "—", "none",
                "- none", "n/a"
            }:

                if prop not in props:
                    props.append(prop)

        breakdown.append({
            "scene_number": number,
            "heading": scene["heading"],
            "title": scene.get(
                "title", f"Scene {number}"
            ),
            "duration_seconds": scene.get(
                "estimated_duration", 0
            ),
            "characters": characters,
            "actions": actions,
            "props": props,
            "costumes": direction.get("costumes", ""),
            "makeup": direction.get(
                "makeup_and_hair", ""
            ),
            "set_design": direction.get(
                "set_design", ""
            ),
            "production_considerations": direction.get(
                "production_considerations", ""
            ),
            "total_shots": len(
                shotlist.get("shots", [])
            ),
            "camera_movements": list(dict.fromkeys(
                shot.get("camera", "")
                for shot in shotlist.get("shots", [])
                if shot.get("camera")
            ))
        })

    return breakdown


def allocate_budget(total_budget, weights):

    total_paise = to_paise(total_budget)

    if total_paise < 0:
        raise ValueError("Budget cannot be negative.")

    if not isinstance(weights, dict):
        raise ValueError("Invalid budget allocation.")

    normalized = {}

    for category in BUDGET_CATEGORIES:

        try:

            weight = Decimal(
                str(weights.get(category, 0))
            )

            if not weight.is_finite():
                weight = Decimal("0")

            normalized[category] = max(
                Decimal("0"),
                weight
            )

        except Exception:

            normalized[category] = Decimal("0")

    total_weight = sum(normalized.values())

    if total_weight <= 0:

        normalized = {
            category: Decimal("1")
            for category in BUDGET_CATEGORIES
        }

        total_weight = sum(normalized.values())

    exact = {
        category: (
            Decimal(total_paise)
            * normalized[category]
            / total_weight
        )
        for category in BUDGET_CATEGORIES
    }

    allocations = {
        category: int(exact[category])
        for category in BUDGET_CATEGORIES
    }

    remaining = total_paise - sum(
        allocations.values()
    )

    ranked = sorted(
        BUDGET_CATEGORIES,
        key=lambda category: (
            exact[category] - allocations[category]
        ),
        reverse=True
    )

    for category in ranked[:remaining]:
        allocations[category] += 1

    items = []

    for category in BUDGET_CATEGORIES:

        amount = allocations[category]

        items.append({
            "category": category,
            "label": category.replace(
                "_", " "
            ).title(),
            "estimated_amount_paise": amount,
            "estimated_amount": amount / 100,
            "actual_amount_paise": 0,
            "actual_amount": 0
        })

    return {
        "total_budget_paise": total_paise,
        "total_budget": total_paise / 100,
        "total_allocated_paise": sum(
            allocations.values()
        ),
        "total_allocated": sum(
            allocations.values()
        ) / 100,
        "total_actual": 0,
        "remaining_budget": total_paise / 100,
        "items": items
    }


async def request_json(
    role,
    prompt,
    max_tokens=1800,
    task="producer_plan"
):

    error = ""

    for attempt in range(2):

        try:

            response = await generate_response(
                role,
                prompt + (
                    f"\nCorrect this error: {error}"
                    if error else ""
                ),
                max_tokens=max_tokens,
                json_mode=True,
                context_size=8192,
                timeout=900,
                detailed=True,
                task=task,
                profile="balanced"
            )

            data = parse_ai_json(response)

            if not isinstance(data, dict):

                raise ValueError(
                    "Expected a JSON object."
                )

            return data

        except ValueError as exc:

            error = str(exc)

            print(
                f"[PRODUCER ERROR] "
                f"Attempt {attempt + 1}: {error}",
                flush=True
            )

    raise ValueError(
        f"Producer generation failed: {error}"
    )


async def generate_production_requirements(
    project,
    breakdown,
    technical_plan
):

    structure = {
        "production_overview": "Execution strategy",
        "production_priorities": [
            "Important production priority"
        ],
        "cast": [
            {
                "character": "Character name",
                "requirement": "Casting requirement",
                "scenes": [1]
            }
        ],
        "crew": [
            {
                "role": "Crew role",
                "quantity": 1,
                "priority": "essential",
                "responsibilities": "Responsibilities"
            }
        ],
        "locations": [
            {
                "name": "Location name",
                "scenes": [1],
                "requirements": "Requirements",
                "permissions": "Permissions required"
            }
        ],
        "equipment": [
            {
                "name": "Equipment name",
                "category": "Camera",
                "quantity": 1,
                "priority": "essential",
                "acquisition": "Rent or borrow"
            }
        ],
        "risks": [
            {
                "risk": "Production risk",
                "impact": "Potential impact",
                "solution": "Practical mitigation"
            }
        ]
    }

    role = """
You are CineCrew's professional film producer.

You manage independent Indian film productions.

Prioritize realistic, affordable and achievable
production requirements.

Do not invent confirmed bookings, cast members,
crew members or rental quotations.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Genre: {project['genre']}
Runtime: {project['runtime']} minutes
Budget: INR {project['budget']}
Production type: {project['production_type']}

APPROVED SCENE BREAKDOWN

{json.dumps(breakdown, ensure_ascii=False, separators=(",", ":"))}

APPROVED TECHNICAL PLAN

{json.dumps(technical_plan, ensure_ascii=False, separators=(",", ":"))}

TASK

Create a practical production requirements plan.

Identify essential cast, crew, locations and
equipment based on the approved creative work.

Combine crew responsibilities when the budget
is limited and doing so is practical.

Include location permissions and safety risks.

All requirements are proposals, not confirmed
bookings or appointments.

Keep entries concise.

Return valid JSON using this exact structure:

{json.dumps(structure, indent=2)}
"""

    data = await request_json(
        role,
        prompt,
        max_tokens=2400,
        task="producer_requirements"
    )

    result = {
        "production_overview": clean_text(
            data.get("production_overview")
        )
    }

    for field in [
        "production_priorities",
        "cast",
        "crew",
        "locations",
        "equipment",
        "risks"
    ]:

        value = data.get(field, [])

        if not isinstance(value, list):
            value = []

        result[field] = value

    if not result["production_overview"]:
        raise ValueError(
            "Production overview is missing."
        )

    return result


async def generate_production_tasks(
    project,
    breakdown,
    requirements
):

    structure = {
        "tasks": [
            {
                "title": "Task title",
                "category": "Pre-production",
                "description": "Actionable description",
                "assigned_role": "Producer",
                "priority": "high",
                "phase": "pre_production",
                "estimated_days": 1
            }
        ],
        "schedule": {
            "pre_production_days": 3,
            "shooting_days": 1,
            "post_production_days": 3,
            "strategy": "Scheduling strategy"
        }
    }

    role = """
You are a professional film production manager.

Create actionable production checklists
and realistic shooting schedules.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Budget: INR {project['budget']}
Runtime: {project['runtime']} minutes

SCENES

{json.dumps(breakdown, ensure_ascii=False, separators=(",", ":"))}

PRODUCTION REQUIREMENTS

{json.dumps(requirements, ensure_ascii=False, separators=(",", ":"))}

TASK

Generate a production checklist covering:

- Casting
- Crew confirmation
- Location scouting and permissions
- Equipment arrangements
- Props and costumes
- Rehearsals
- Shooting
- Data backups
- Editing
- Sound and music
- Final delivery

Use priority values high, medium or low.

Use phase values pre_production,
production or post_production.

Do not invent confirmed dates.

Estimate the required production days.

Return valid JSON only:

{json.dumps(structure, indent=2)}
"""

    data = await request_json(
        role,
        prompt,
        max_tokens=2200,
        task="producer_tasks"
    )

    raw_tasks = data.get("tasks", [])

    if not isinstance(raw_tasks, list):
        raise ValueError("Invalid production tasks.")

    tasks = []

    for raw in raw_tasks:

        if not isinstance(raw, dict):
            continue

        title = clean_text(raw.get("title"))

        if not title:
            continue

        priority = clean_text(
            raw.get("priority", "medium")
        ).lower()

        if priority not in {
            "high", "medium", "low"
        }:
            priority = "medium"

        phase = clean_text(
            raw.get("phase", "pre_production")
        ).lower()

        if phase not in {
            "pre_production",
            "production",
            "post_production"
        }:
            phase = "pre_production"

        try:

            days = max(
                1,
                int(raw.get("estimated_days", 1))
            )

        except (ValueError, TypeError):

            days = 1

        tasks.append({
            "title": title,
            "category": clean_text(
                raw.get("category", "General")
            ),
            "description": clean_text(
                raw.get("description", "")
            ),
            "assigned_role": clean_text(
                raw.get("assigned_role", "Producer")
            ),
            "priority": priority,
            "phase": phase,
            "estimated_days": days,
            "status": "pending"
        })

    if not tasks:
        raise ValueError(
            "No production tasks generated."
        )

    schedule = data.get("schedule", {})

    if not isinstance(schedule, dict):
        schedule = {}

    for field in [
        "pre_production_days",
        "shooting_days",
        "post_production_days"
    ]:

        try:

            schedule[field] = max(
                1,
                int(schedule.get(field, 1))
            )

        except (ValueError, TypeError):

            schedule[field] = 1

    schedule["total_days"] = sum(
        schedule[field]
        for field in [
            "pre_production_days",
            "shooting_days",
            "post_production_days"
        ]
    )

    return {
        "tasks": tasks,
        "schedule": schedule
    }


async def generate_budget_plan(
    project,
    requirements
):

    structure = {
        "weights": {
            category: 10
            for category in BUDGET_CATEGORIES
        },
        "budget_strategy": "Cost control strategy",
        "cost_saving_opportunities": [
            "Practical cost saving opportunity"
        ]
    }

    role = """
You are a film production budget planner.

Plan realistic independent film budgets in INR.

Return relative allocation weights.
Python will calculate the final amounts.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Available budget: INR {project['budget']}
Runtime: {project['runtime']} minutes

PRODUCTION REQUIREMENTS

{json.dumps(requirements, ensure_ascii=False, separators=(",", ":"))}

TASK

Distribute the available budget using relative
weights for each budget category.

Use non-negative numeric weights.

A category that requires no spending can use zero.

Reserve a reasonable contingency where possible.

Prioritize essential production requirements.

Do not invent exact rental quotations.

Return valid JSON only:

{json.dumps(structure, indent=2)}
"""

    data = await request_json(
        role,
        prompt,
        max_tokens=1000,
        task="producer_budget"
    )

    budget = allocate_budget(
        project["budget"],
        data.get("weights", {})
    )

    budget["budget_strategy"] = clean_text(
        data.get("budget_strategy")
    )

    opportunities = data.get(
        "cost_saving_opportunities", []
    )

    budget["cost_saving_opportunities"] = (
        opportunities
        if isinstance(opportunities, list)
        else []
    )

    return budget


async def generate_production_plan(
    context,
    progress_callback=None
):

    project = context["project"]

    technical_plan = context[
        "cinematography"
    ].get("technical_plan", {})

    async def progress(stage, percentage):

        print(
            f"[PRODUCER] {stage} - {percentage}%",
            flush=True
        )

        if progress_callback:
            await progress_callback(
                stage, percentage
            )

    await progress(
        "Analyzing approved departments", 5
    )

    breakdown = build_production_breakdown(
        context
    )

    await progress(
        "Generating production requirements", 15
    )

    requirements = await generate_production_requirements(
        project,
        breakdown,
        technical_plan
    )

    await progress(
        "Creating tasks and schedule", 45
    )

    execution = await generate_production_tasks(
        project,
        breakdown,
        requirements
    )

    await progress(
        "Calculating production budget", 75
    )

    budget = await generate_budget_plan(
        project,
        requirements
    )

    result = {
        "production_overview": requirements[
            "production_overview"
        ],
        "production_priorities": requirements[
            "production_priorities"
        ],
        "scene_breakdown": breakdown,
        "cast": requirements["cast"],
        "crew": requirements["crew"],
        "locations": requirements["locations"],
        "equipment": requirements["equipment"],
        "risks": requirements["risks"],
        "tasks": execution["tasks"],
        "schedule": execution["schedule"],
        "budget": budget,
        "total_scenes": len(breakdown),
        "total_shots": sum(
            scene["total_shots"]
            for scene in breakdown
        ),
        "total_tasks": len(execution["tasks"]),
        "completed_tasks": 0,
        "readiness_percentage": 0
    }

    await progress(
        "Production plan generated", 100
    )

    return result
