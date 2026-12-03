
import json

from core.department_context import compact_json
import uuid
import re

from core.llm import generate_response
from screenplay.utils import parse_ai_json


SHOT_FIELDS = [
    "shot_size",
    "camera",
    "style",
    "characters",
    "props",
    "action",
    "blocking"
]


def normalize_text(value):

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, list):
        return ", ".join(
            normalize_text(item)
            for item in value
            if item is not None
        )

    if isinstance(value, dict):
        return "; ".join(
            f"{key}: {normalize_text(item)}"
            for key, item in value.items()
        )

    if value is None:
        return ""

    return str(value)


def extract_screenplay_blocks(scene):

    blocks = []
    speaker = ""

    for index, block in enumerate(
        scene.get("blocks", []), start=1
    ):

        block_type = block.get("type", "")
        text = block.get("text", "")

        if block_type == "character":
            speaker = text.strip().upper()

        blocks.append({
            "block_id": index,
            "type": block_type,
            "speaker": (
                speaker
                if block_type == "dialogue"
                else ""
            ),
            "text": text
        })

    return blocks


def normalize_dialogue_refs(value, blocks):

    valid_ids = {
        block["block_id"]
        for block in blocks
        if block["type"] == "dialogue"
    }

    refs = []

    def collect(item):

        if item is None:
            return

        if isinstance(item, bool):
            return

        if isinstance(item, int):
            refs.append(item)
            return

        if isinstance(item, float):

            if item.is_integer():
                refs.append(int(item))

            return

        if isinstance(item, (list, tuple)):

            for entry in item:
                collect(entry)

            return

        if isinstance(item, dict):

            for key in [
                "block_id",
                "dialogue_id",
                "id",
                "dialogue_refs",
                "refs",
                "reference"
            ]:

                if key in item:
                    collect(item[key])
                    break

            return

        if isinstance(item, str):

            text = item.strip()

            if text.lower() in {
                "",
                "none",
                "null",
                "n/a",
                "na",
                "no dialogue",
                "no dialogue refs",
                "no dialogue references",
                "silent",
                "silence",
                "-",
                "—",
                "[]"
            }:
                return

            if re.fullmatch(r"\d+", text):

                refs.append(int(text))
                return

            try:

                parsed = json.loads(text)

                if not isinstance(parsed, str):

                    collect(parsed)
                    return

            except (ValueError, TypeError):
                pass

            if re.fullmatch(
                r"[\d\s,\[\];]+",
                text
            ):

                refs.extend(
                    int(number)
                    for number in re.findall(
                        r"\d+",
                        text
                    )
                )

                return

            parts = re.split(
                r"[,;]+",
                text
            )

            if len(parts) > 1:

                for part in parts:
                    collect(part)

                return

            match = re.fullmatch(
                r"(?:block(?:_id)?|"
                r"dialogue(?:_id)?|"
                r"ref(?:erence)?|id)"
                r"[\s_:#-]*(\d+)",
                text,
                flags=re.IGNORECASE
            )

            if match:

                refs.append(
                    int(match.group(1))
                )

                return

    collect(value)

    valid_refs = list(dict.fromkeys(
        ref
        for ref in refs
        if ref in valid_ids
    ))

    invalid_refs = [
        ref
        for ref in refs
        if ref not in valid_ids
    ]

    if invalid_refs:

        print(
            f"[DIALOGUE WARNING] Ignored invalid "
            f"references: {invalid_refs}",
            flush=True
        )

    return valid_refs


def resolve_dialogue(dialogue_refs, blocks):

    dialogue_map = {
        block["block_id"]: block
        for block in blocks
        if block["type"] == "dialogue"
    }

    dialogue = []

    for ref in dialogue_refs:

        if ref not in dialogue_map:

            raise ValueError(
                f"Invalid dialogue reference: {ref}"
            )

        block = dialogue_map[ref]

        speaker = block.get(
            "speaker", ""
        ).strip()

        text = block.get(
            "text", ""
        )

        if speaker:

            dialogue.append(
                f"{speaker}: {text}"
            )

        else:

            dialogue.append(text)

    return "\n".join(dialogue) or "—"


def calculate_shot_target(scene, mode):

    blocks = scene.get("blocks", [])

    dialogue_count = sum(
        block.get("type") == "dialogue"
        for block in blocks
    )

    action_count = sum(
        block.get("type") == "action"
        for block in blocks
    )

    if mode == "quick":

        return max(
            2,
            dialogue_count + action_count
        )

    return max(
        3,
        dialogue_count * 2 + action_count + 2
    )


def validate_shots(data, scene, blocks):

    if not isinstance(data, dict):

        raise ValueError(
            "Invalid shot list response."
        )

    raw_shots = data.get("shots")

    if not isinstance(raw_shots, list):

        raise ValueError(
            "Missing shot list."
        )

    if not raw_shots:

        raise ValueError(
            "Shot list is empty."
        )

    shots = []
    covered_dialogue = set()

    for index, raw in enumerate(
        raw_shots, start=1
    ):

        if not isinstance(raw, dict):

            raise ValueError(
                "Invalid shot object."
            )

        shot = {}

        for field in SHOT_FIELDS:

            value = normalize_text(
                raw.get(field)
            )

            if not value:

                if field in [
                    "characters",
                    "props"
                ]:

                    value = "—"

                else:

                    raise ValueError(
                        f"Shot {index}: missing {field}"
                    )

            shot[field] = value

        raw_refs = raw.get(
            "dialogue_refs",
            []
        )

        refs = normalize_dialogue_refs(
            raw_refs,
            blocks
        )

        print(
            f"[DIALOGUE REFS] "
            f"Shot {index}: "
            f"{raw_refs!r} -> {refs}",
            flush=True
        )

        shot["dialogue_refs"] = refs

        shot["dialogue"] = resolve_dialogue(
            refs,
            blocks
        )

        covered_dialogue.update(refs)

        shot.update({
            "id": str(uuid.uuid4()),
            "scene_number": scene["scene_number"],
            "shot_number": index,
            "version": 1
        })

        shots.append(shot)

    required_dialogue = {
        block["block_id"]
        for block in blocks
        if block["type"] == "dialogue"
    }

    missing_dialogue = (
        required_dialogue - covered_dialogue
    )

    if missing_dialogue:

        raise ValueError(
            "Missing screenplay dialogue blocks: "
            f"{sorted(missing_dialogue)}. "
            "Assign these exact integer block IDs "
            "to appropriate shots using dialogue_refs."
        )

    return shots


async def generate_scene_shotlist(
    project,
    scene,
    direction,
    vision=None,
    mode="professional",
    feedback=""
):

    scene_number = scene["scene_number"]

    blocks = extract_screenplay_blocks(scene)

    target = calculate_shot_target(
        scene,
        mode
    )

    dialogue_blocks = [
        {
            "block_id": block["block_id"],
            "speaker": block["speaker"],
            "text": block["text"]
        }
        for block in blocks
        if block["type"] == "dialogue"
    ]

    valid_dialogue_ids = [
        block["block_id"]
        for block in dialogue_blocks
    ]

    example_refs = (
        [valid_dialogue_ids[0]]
        if valid_dialogue_ids
        else []
    )

    print(
        f"[CINEMATOGRAPHY] Scene {scene_number}",
        flush=True
    )

    print(
        f"[CINEMATOGRAPHY] Target shots: {target}",
        flush=True
    )

    print(
        f"[CINEMATOGRAPHY] Valid dialogue IDs: "
        f"{valid_dialogue_ids}",
        flush=True
    )

    structure = {
        "shots": [
            {
                "shot_size": "Medium Close Up",
                "camera": "Static",
                "style": "Eye Level, Single",
                "characters": "Character names",
                "props": "Required props or —",
                "action": "Visible physical action",
                "blocking": "Actor positions and movement",
                "dialogue_refs": example_refs
            }
        ]
    }

    role = """
You are CineCrew's professional director
of photography.

Create detailed, production-ready shot lists
for independent films.

Think like a cinematographer working alongside
a professional film director.

Preserve the approved screenplay and
director's creative vision.

Follow the requested JSON structure exactly.

Dialogue references must be integer block IDs,
not dialogue text or character names.
"""

    prompt = f"""
PRODUCTION

Title: {project['title']}
Genre: {project['genre']}
Budget: INR {project['budget']}

SCENE

Scene number: {scene_number}
Heading: {scene['heading']}
Target duration: {scene.get('estimated_duration', 0)} seconds

APPROVED SCREENPLAY BLOCKS

{compact_json(blocks, ensure_ascii=False)}

APPROVED DIALOGUE BLOCKS

{compact_json(dialogue_blocks, ensure_ascii=False)}

VALID DIALOGUE REFERENCE IDS

{compact_json(valid_dialogue_ids)}

These are the only valid dialogue reference IDs.

Every ID listed above must appear in at least
one appropriate shot.

If the list is empty, every shot must use
an empty dialogue_refs array.

DIRECTOR'S CREATIVE VISION

{compact_json(vision or {}, ensure_ascii=False)}

APPROVED SCENE DIRECTION

{compact_json(direction, ensure_ascii=False)}

TASK

Create a complete professional shot list
covering this scene from beginning to end.

Suggested shot count: {target}

The shot count is a guideline, not a fixed limit.

SHOT SIZE OPTIONS

- Establishing Shot
- Extreme Wide Shot
- Wide Shot
- Medium Wide Shot
- Medium Shot
- Medium Close Up
- Close Up
- Extreme Close Up
- Close Two Shot
- Insert

CAMERA MOVEMENT OPTIONS

- Static
- Pan
- Tilt
- Dolly In
- Dolly Out
- Push In
- Pull Out
- Tracking
- Handheld
- Steadicam
- Gimbal
- Crane

STYLE OPTIONS

- Eye Level
- High Angle
- Low Angle
- Overhead
- Dutch Angle
- Single
- Two Shot
- Over the Shoulder
- Point of View

Combine styles when appropriate.

MANDATORY RULES

1. Cover every important action and dialogue.

2. Use actual screenplay character names.

3. Specify relevant props.

4. Describe visible physical action.

5. Describe actor positions and movement.

6. Maintain eyeline and spatial continuity.

7. Respect the 180-degree rule unless a
   deliberate creative exception is justified.

8. Include reaction shots and inserts
   where dramatically necessary.

9. Do not invent or rewrite dialogue.

10. Reference dialogue using its exact block_id.

11. Every approved dialogue block must
    appear in at least one appropriate shot.

12. For silent shots use dialogue_refs: [].

13. Use achievable camera movements.

14. Keep all text fields concise and specific. In quick mode, use short phrases; never omit a necessary shot or dialogue reference.

15. Return valid JSON only.

16. dialogue_refs must be a JSON array
    containing integers only.

17. Never place dialogue text, character names,
    descriptions, or words inside dialogue_refs.

18. Never use "None", "N/A", or "No dialogue"
    inside dialogue_refs.

19. Do not reference action, character,
    parenthetical, or camera blocks as dialogue.

20. Use only these valid dialogue IDs:

    {compact_json(valid_dialogue_ids)}

21. Do not assign dialogue to unrelated shots.

22. Keep shots in screenplay order.
23. Vary framing only when motivated by story; use masters, singles, reactions and inserts where useful.
24. Include every visible performer in characters, including extras mentioned in action.
25. Reuse practical camera positions and preserve screen direction; avoid gratuitous moves.

FILMMAKER REVISION REQUEST (if any):
{feedback}


OUTPUT STRUCTURE

{compact_json(structure, indent=2, ensure_ascii=False)}

Return the complete shots array.

The example above shows the required format.
Generate all necessary shots for this scene.
"""

    error = ""

    for attempt in range(2):

        try:

            print(
                f"[CINEMATOGRAPHY] "
                f"Scene {scene_number}, "
                f"attempt {attempt + 1}",
                flush=True
            )

            correction = ""

            if error:

                correction = f"""

PREVIOUS RESPONSE VALIDATION ERROR

{error}

Correct the error and regenerate the
complete shot list.

Use only these dialogue reference IDs:

{compact_json(valid_dialogue_ids)}

Every dialogue ID must appear in at least
one appropriate shot.

For silent shots use an empty array.

Return valid JSON only.
"""

            response = await generate_response(
                role,
                prompt + correction,
                max_tokens=(
                    2400
                    if mode == "quick"
                    else 4096
                ),
                json_mode=True,
                context_size=8192,
                timeout=900,
                detailed=True, task="shotlist", profile=mode
            )

            data = parse_ai_json(response)

            shots = validate_shots(
                data,
                scene,
                blocks
            )

            print(
                f"[CINEMATOGRAPHY] "
                f"Scene {scene_number}: "
                f"{len(shots)} shots completed.",
                flush=True
            )

            return {
                "scene_number": scene_number,
                "scene_id": scene.get("id"),
                "heading": scene["heading"],
                "title": scene.get(
                    "title",
                    f"Scene {scene_number}"
                ),
                "source_scene_version": scene.get(
                    "version", 1
                ),
                "generation_mode": mode,
                "total_shots": len(shots),
                "shots": shots,
                "version": 1
            }

        except ValueError as exc:

            error = str(exc)

            print(
                f"[SHOT LIST ERROR] {error}",
                flush=True
            )

    raise ValueError(
        f"Shot list failed for scene "
        f"{scene_number}: {error}"
    )
