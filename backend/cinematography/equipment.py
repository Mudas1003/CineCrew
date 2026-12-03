import json

from core.department_context import compact_json

from core.llm import generate_response
from screenplay.utils import parse_ai_json
from cinematography.shotlist import normalize_text


async def generate_equipment_plan(
    project,
    visual_plan,
    technical_plans,
    mode="professional"
):

    scene_requirements = [
        {
            "scene_number": plan["scene_number"],
            "equipment": plan.get(
                "equipment_required", ""
            ),
            "alternatives": plan.get(
                "low_budget_alternatives", ""
            )
        }
        for plan in technical_plans
    ]

    structure = {
        "equipment": [
            {
                "category": "Camera",
                "item": "Equipment description",
                "quantity": 1,
                "priority": "essential",
                "purpose": "Production purpose",
                "acquisition": "rent",
                "alternative": "Affordable alternative"
            }
        ],
        "budget_strategy": "Practical budget strategy"
    }

    role = """
You are CineCrew's cinematography equipment
coordinator.

Prepare a consolidated equipment requirement
list for an independent film.

Avoid unnecessary purchases and duplicate items.
"""

    prompt = f"""
Film: {project['title']}
Total production budget: INR {project['budget']}

VISUAL PLAN

{compact_json(visual_plan, ensure_ascii=False)}

SCENE EQUIPMENT REQUIREMENTS

{compact_json(scene_requirements, ensure_ascii=False)}

Create a consolidated equipment list.

Consider cameras, lenses, tripods, gimbals,
lighting, reflectors, batteries, storage,
monitoring and essential accessories.

Do not include equipment that is unnecessary.

Priority must be one of:
essential, recommended, optional.

Acquisition must be one of:
existing, rent, borrow, purchase.

Quantity must be a positive integer.
Use the quantity required simultaneously,
not the sum across all scenes.

Do not invent prices or claim equipment
is already available.

Return valid JSON using this structure:

{compact_json(structure, indent=2)}
"""

    error = ""

    for attempt in range(2):

        try:

            response = await generate_response(
                role,
                prompt + (
                    f"\nCorrect this error: {error}"
                    if error else ""
                ),
                max_tokens=1600 if mode == "quick" else 2400,
                json_mode=True,
                context_size=8192,
                timeout=600,
                detailed=True
            )

            data = parse_ai_json(response)

            items = data.get("equipment")

            if not isinstance(items, list) or not items:
                raise ValueError("Equipment list is empty.")

            equipment = []
            seen = set()

            for item in items:

                if not isinstance(item, dict):
                    raise ValueError("Invalid equipment item.")

                name = normalize_text(item.get("item"))

                if not name:
                    raise ValueError("Missing equipment name.")

                category = normalize_text(
                    item.get("category")
                ) or "General"

                key = (
                    category.lower(),
                    name.lower()
                )

                if key in seen:
                    continue

                seen.add(key)

                quantity = item.get("quantity", 1)

                try:
                    quantity = int(quantity)
                except (TypeError, ValueError):
                    quantity = 1

                priority = normalize_text(
                    item.get("priority")
                ).lower()

                if priority not in {
                    "essential",
                    "recommended",
                    "optional"
                }:
                    priority = "recommended"

                acquisition = normalize_text(
                    item.get("acquisition")
                ).lower()

                if acquisition not in {
                    "existing",
                    "rent",
                    "borrow",
                    "purchase"
                }:
                    acquisition = "rent"

                equipment.append({
                    "category": category,
                    "item": name,
                    "quantity": max(1, quantity),
                    "priority": priority,
                    "purpose": normalize_text(
                        item.get("purpose")
                    ),
                    "acquisition": acquisition,
                    "alternative": normalize_text(
                        item.get("alternative")
                    ),
                    "estimated_cost": None,
                    "availability_confirmed": False
                })

            budget_strategy = normalize_text(
                data.get("budget_strategy")
            )

            if not budget_strategy:
                raise ValueError("Missing budget strategy.")

            return {
                "equipment": equipment,
                "total_items": len(equipment),
                "budget_strategy": budget_strategy,
                "generation_mode": mode,
                "version": 1
            }

        except ValueError as exc:

            error = str(exc)

            print(
                f"[EQUIPMENT ERROR] {error}",
                flush=True
            )

    raise ValueError(
        f"Equipment plan failed: {error}"
    )