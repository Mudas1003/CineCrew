import json
import math
import re

from core.llm import generate_response
from core.context_manager import compact_previous_scenes
from screenplay.quality import assess_scene
from screenplay.dialogue_language import dialogue_guidance, example_dialogue, assess_dialogue

from screenplay.utils import (
    validate_required_fields,
    require_text
)


ALLOWED_BLOCK_TYPES = {
    "action",
    "character",
    "dialogue",
    "parenthetical",
    "transition",
    "camera"
}


BLOCK_MARKERS = {
    "A": "action",
    "C": "character",
    "D": "dialogue",
    "P": "parenthetical",
    "M": "camera",
    "T": "transition"
}


# ==========================================
# SCENE REQUIREMENTS
# ==========================================

def get_scene_requirements(duration, character_count, dialogue_style="balanced"):

    minutes = duration / 60
    visual = dialogue_style == "visual"
    rate = 5 if dialogue_style == "dialogue" else 3

    return {
        "minimum_words": max(
            25,
            math.ceil(minutes * 85)
        ),

        "minimum_action_blocks": max(
            2,
            math.ceil(minutes * 3)
        ),

        "minimum_dialogues": (
            max(2, math.ceil(minutes * rate))
            if character_count >= 2 and not visual
            else 0
        ),

        "minimum_speakers": (
            2 if character_count >= 2 and not visual else 0
        )
    }


# ==========================================
# AUTOMATIC FORMATTING REPAIR
# ==========================================

def repair_screenplay_blocks(blocks):

    repaired = []
    warnings = []

    index = 0

    while index < len(blocks):

        block = blocks[index]

        block_type = block.get("type")
        text = str(block.get("text", "")).strip()

        if not text:

            warnings.append(
                "Removed an empty screenplay block."
            )

            index += 1
            continue

        if block_type == "character":

            character_name = text.upper()

            next_index = index + 1

            parentheticals = []

            while (
                next_index < len(blocks)
                and blocks[next_index]["type"]
                == "parenthetical"
            ):

                parentheticals.append(
                    blocks[next_index]
                )

                next_index += 1

            has_dialogue = (
                next_index < len(blocks)
                and blocks[next_index]["type"]
                == "dialogue"
                and blocks[next_index]["text"].strip()
            )

            if not has_dialogue:

                warnings.append(
                    f"Removed unused character cue: "
                    f"{character_name}"
                )

                index = next_index
                continue

            repaired.append({
                "type": "character",
                "text": character_name
            })

            if parentheticals:

                combined = "; ".join(
                    p["text"].strip("() ")
                    for p in parentheticals
                    if p["text"].strip("() ")
                )

                if combined:

                    repaired.append({
                        "type": "parenthetical",
                        "text": combined
                    })

            repaired.append({
                "type": "dialogue",
                "text": blocks[next_index]["text"].strip()
            })

            index = next_index + 1
            continue

        if block_type == "dialogue":

            if not repaired or repaired[-1]["type"] not in {
                "character",
                "parenthetical",
                "dialogue"
            }:

                raise ValueError(
                    "Dialogue has no identifiable speaker."
                )

        if block_type == "parenthetical":

            if not repaired or repaired[-1]["type"] not in {
                "character",
                "dialogue"
            }:

                warnings.append(
                    "Removed misplaced parenthetical."
                )

                index += 1
                continue

            if (
                index + 1 >= len(blocks)
                or blocks[index + 1]["type"] != "dialogue"
            ):

                warnings.append(
                    "Removed parenthetical without dialogue."
                )

                index += 1
                continue

        repaired.append({
            "type": block_type,
            "text": text
        })

        index += 1

    if not repaired:

        raise ValueError(
            "No usable screenplay blocks were generated."
        )

    return repaired, warnings


# ==========================================
# CONTINUITY SUMMARY RECOVERY
# ==========================================

def recover_continuity_summary(blocks):

    meaningful_blocks = [
        block["text"]
        for block in blocks
        if block["type"] in {
            "action",
            "dialogue"
        }
    ]

    if not meaningful_blocks:

        raise ValueError(
            "Cannot recover scene continuity."
        )

    ending = " ".join(
        meaningful_blocks[-3:]
    )

    return (
        "Scene ending excerpt: "
        + ending[:700]
    )


# ==========================================
# SCREENPLAY MARKUP PARSER
# ==========================================

def parse_generated_scene(raw_text, heading, allowed_characters=None):

    if not isinstance(raw_text, str):

        raise ValueError(
            "Screenplay response must be text."
        )

    from screenplay.markup_normalizer import normalize_generated_markup
    raw_text, warnings = normalize_generated_markup(raw_text, heading, allowed_characters)
    blocks = []
    summary = ""
    completed = False

    for raw_line in raw_text.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        if line.startswith("```"):
            continue

        if line.upper().rstrip(".") == "END_SCENE":

            completed = True
            break

        match = re.match(
            r"^([ACDPMTS])\s*:\s*(.*)$",
            line,
            re.IGNORECASE
        )

        if not match:
            # Recover obvious prose only; never guess an unlabelled speaker.
            if (not summary and len(line.split()) >= 5
                    and line.endswith((".", "!"))
                    and not re.match(r"^[A-Z]+\s*:", line)
                    and not line.isupper()
                    and (not blocks or blocks[-1]["type"] in {"action", "dialogue"})
                    and re.search(r"\b(looks|turns|stops|walks|sits|stands|smiles|takes|places|opens|closes|nods|pauses|reaches|steps|glances|decides|tries|leaves|enters|waits|holds|moves|pulls|pushes|picks|puts|watches|checks|sets|raises|lowers)\b", line)):
                blocks.append({"type": "action", "text": line})
                warnings.append("Recovered an unmarked action line; review.")
                continue
            raise ValueError(f"Invalid screenplay markup: {line[:100]}")

        marker, content = match.groups()

        marker = marker.upper()
        content = content.strip()

        if marker == "S":

            if content:
                summary = content

            continue

        if not content:
            continue

        block_type = BLOCK_MARKERS[marker]

        if block_type == "character":

            content = content.upper()

        elif block_type == "parenthetical":

            content = content.strip("() ")

        blocks.append({
            "type": block_type,
            "text": content
        })

    if not completed:

        raise ValueError(
            "Scene incomplete: missing END_SCENE."
        )

    if not blocks:

        raise ValueError(
            "No screenplay blocks generated."
        )

    blocks, repair_warnings = (
        repair_screenplay_blocks(blocks)
    )

    warnings.extend(repair_warnings)

    if not summary:

        summary = recover_continuity_summary(
            blocks
        )

        warnings.append(
            "AI omitted the continuity summary. "
            "A scene-ending excerpt was used instead."
        )

    return {
        "heading": heading.strip(),
        "blocks": blocks,
        "continuity_summary": summary,
        "quality_warnings": warnings
    }


# ==========================================
# SCREENPLAY VALIDATION
# ==========================================

def validate_screenplay_scene(
    scene,
    requirements=None,
    expected_heading=None,
    allowed_characters=None
):

    validate_required_fields(
        scene,
        [
            "heading",
            "blocks",
            "continuity_summary"
        ]
    )

    heading = require_text(
        scene,
        "heading"
    )

    require_text(
        scene,
        "continuity_summary"
    )

    if expected_heading and (
        heading.strip().upper()
        != expected_heading.strip().upper()
    ):

        raise ValueError(
            "Scene heading differs from the outline."
        )

    blocks = scene["blocks"]

    if not isinstance(blocks, list) or not blocks:

        raise ValueError(
            "Scene must contain screenplay blocks."
        )

    word_count = 0
    dialogue_count = 0
    action_count = 0

    speakers = set()

    previous_type = None
    active_speaker = None
    awaiting_dialogue = False

    allowed_names = {
        name.strip().upper()
        for name in (allowed_characters or [])
        if isinstance(name, str)
    }

    for block in blocks:

        validate_required_fields(
            block,
            ["type", "text"]
        )

        block_type = block["type"]

        if block_type not in ALLOWED_BLOCK_TYPES:

            raise ValueError(
                f"Invalid block type: {block_type}"
            )

        text = require_text(
            block,
            "text"
        )

        if awaiting_dialogue and block_type not in {
            "parenthetical",
            "dialogue"
        }:

            raise ValueError(
                "Character cue has no dialogue."
            )

        if block_type == "character":

            active_speaker = text.upper()

            if allowed_names and (
                active_speaker not in allowed_names
            ):

                raise ValueError(
                    f"Unexpected speaker: {text}"
                )

            block["text"] = active_speaker

            awaiting_dialogue = True

        elif block_type == "dialogue":

            if previous_type not in {
                "character",
                "parenthetical",
                "dialogue"
            } or not active_speaker:

                raise ValueError(
                    "Dialogue requires a character cue."
                )

            dialogue_count += 1

            speakers.add(active_speaker)

            word_count += len(text.split())

            awaiting_dialogue = False

        elif block_type == "action":

            action_count += 1

            word_count += len(text.split())

            active_speaker = None

        elif block_type == "parenthetical":

            if previous_type not in {
                "character",
                "dialogue"
            }:

                raise ValueError(
                    "Invalid parenthetical placement."
                )

            block["text"] = text.strip("() ")

            awaiting_dialogue = True

        else:

            active_speaker = None

        previous_type = block_type

    if awaiting_dialogue:

        raise ValueError(
            "Scene ends with incomplete dialogue."
        )

    if word_count == 0:

        raise ValueError(
            "Scene contains no dramatic content."
        )

    if requirements:

        if word_count < requirements["minimum_words"]:

            raise ValueError(
                f"Scene too short: {word_count} words. "
                f"Minimum required: "
                f"{requirements['minimum_words']}."
            )

        if action_count < requirements[
            "minimum_action_blocks"
        ]:

            raise ValueError(
                f"Insufficient action descriptions: {action_count}; required {requirements['minimum_action_blocks']}."
            )

        if dialogue_count < requirements[
            "minimum_dialogues"
        ]:

            raise ValueError(
                f"Insufficient dialogue: {dialogue_count} blocks; required {requirements['minimum_dialogues']}."
            )

        if len(speakers) < requirements[
            "minimum_speakers"
        ]:

            raise ValueError(
                f"Insufficient character interaction: {len(speakers)} speakers; required {requirements['minimum_speakers']}."
            )

    scene["quality_metrics"] = {
        "word_count": word_count,
        "dialogue_count": dialogue_count,
        "action_count": action_count,
        "speakers": sorted(speakers)
    }

    return scene


# ==========================================
# AI SCREENPLAY GENERATION
# ==========================================

async def write_screenplay_scene(project, story_bible, scene_outline, previous_scenes=None, next_scene=None, mode="professional", checkpoint=None, on_checkpoint=None):
    from collections import Counter
    from core.model_router import resolve_route
    seconds = scene_outline["target_duration_seconds"]
    names = scene_outline["characters"]
    number = scene_outline["scene_number"]
    heading = scene_outline["heading"]
    purpose = " ".join(str(scene_outline.get(k, "")) for k in ("summary", "objective", "emotional_beat")).lower()
    style = "visual" if re.search(r"\b(?:silent scene|without dialogue|no dialogue|wordless|silent montage)\b", purpose) else "dialogue" if re.search(r"\b(?:conversation|argument|interview|confession|dialogue-heavy)\b", purpose) else "balanced"
    requirements = get_scene_requirements(seconds, len(names), style)
    words = max(requirements["minimum_words"], math.ceil(seconds * 1.8))
    route = resolve_route("screenplay_scene", mode, role="Indian cinema screenwriter")
    cloud = route["provider"] != "ollama"
    count = 1 if cloud else max(1, math.ceil(words / 65))
    route_key = f'{route["provider"]}/{route["model"]}'
    blocks, warnings = [], []
    ending = ""
    def repeated(items):
        lines = [re.sub(r"[^\w\s]", "", b["text"].casefold()).strip() for b in items if b["type"] in {"action", "dialogue"}]
        return any(n >= 2 for n in Counter(x for x in lines if len(x.split()) >= 4).values())
    checkpoint = checkpoint or {}
    if checkpoint.get("scene_number") == number and checkpoint.get("total") == count and checkpoint.get("route_key") == route_key:
        blocks = checkpoint.get("blocks", [])[:]
        warnings = checkpoint.get("warnings", [])[:]
        ending = checkpoint.get("ending", "")
        start = checkpoint.get("completed", 0)
    else:
        start = 0
    for i in range(start, count):
        target = math.ceil(words / count)
        stage = "Complete the scene" if count == 1 else ("Opening" if i == 0 else "Resolution: reach the planned ending" if i == count-1 else "Development: advance the conflict")
        error = ""
        repair_source = ""
        for attempt in range(1, 4):
            print(f"[SCREENPLAY] Scene {number} | Beat {i+1}/{count} | Attempt {attempt}/3", flush=True)
            repair_instruction = ("Expand this previous draft while retaining its events, existing dialogue and ending. Return the entire corrected scene in markup:\n" + repair_source) if repair_source else ""
            prompt = f"""Write {"the entire scene with a beginning, development and planned ending" if cloud else f"only beat {i+1} of {count}: {stage}"}.
Scene plan: {json.dumps(scene_outline, ensure_ascii=False, separators=(',', ':'))}
Story: {str(story_bible.get('logline',''))[:350]}
Previous scene: {json.dumps(compact_previous_scenes(previous_scenes or []), ensure_ascii=False)[-450:]}
Previous beat ending: {ending[-500:]}
Instructions: {project.get('creative_instructions','')}
Action language: {project['screenplay_language']}. Dialogue language: {project['dialogue_language']}.
{dialogue_guidance(project['dialogue_language'])}
Each reply must respond to the preceding line; use short idiomatic spoken sentences, not literal English translations. Keep pronouns and gender consistent. Avoid repeating the example dialogue.
Allowed speakers: {', '.join(names)}. Stay in the planned location. Do not repeat previous events or dialogue.
Write about {target} dramatic words (minimum {math.ceil(target*.85)}). Scene style: {style}. For the complete scene include at least {requirements["minimum_dialogues"]} separate spoken dialogue blocks, {requirements["minimum_speakers"]} distinct speakers and {requirements["minimum_action_blocks"]} action blocks. For a partial beat, contribute a proportional share; do not pad with filler. Reach the planned ending only in the final beat or complete scene.
Every action line starts A:. Every speaker line starts C:, followed by D: dialogue. Optional P: before D:. End with S: actual ending summary, then END_SCENE. Do not print the scene heading. No Markdown. Use the exact markers A:, C:, D:, P:, S: and END_SCENE. Example: A: Kabir sits.\nC: KABIR\nD: Tum yahan?\nS: Kabir meets Meera.\nEND_SCENE
{('Correct previous error: '+error[:300]) if error else ''}
{repair_instruction}"""
            beat = None
            raw = None
            try:
                raw = await generate_response(role="Indian cinema screenwriter", prompt=prompt, max_tokens=max(2048 if cloud else 384,target*6+128), context_size=4096 if len(prompt.encode())//3+max(384,target*6+128)+512 <=4096 else 8192, timeout=600, detailed=True, compact_mode=not cloud and mode != "professional", task="screenplay_scene", profile=mode)
                beat = parse_generated_scene(raw, heading, names)
                beat = validate_screenplay_scene(beat, expected_heading=heading, allowed_characters=names)
                if beat["quality_metrics"]["word_count"] < math.ceil(target*.85):
                    raise ValueError(f"Beat too short: {beat['quality_metrics']['word_count']} words; required {math.ceil(target*.85)}. Develop action and dialogue.")
                if repeated(blocks + beat["blocks"]):
                    raise ValueError("Repeated action or dialogue; advance the story.")
                if i == count-1:
                    candidate = {"heading": heading, "blocks": blocks+beat["blocks"], "continuity_summary": beat["continuity_summary"]}
                    validate_screenplay_scene(candidate, requirements, heading, names)
                    if assess_scene(candidate, words, len(names), mode)["retry"]:
                        raise ValueError("Combined scene too short; expand this final beat.")
                language = assess_dialogue(beat, project["dialogue_language"])
                if language["suspect"]:
                    raise ValueError("Dialogue language mismatch. " + dialogue_guidance(project["dialogue_language"]))
                blocks.extend(beat["blocks"])
                warnings.extend(beat.get("quality_warnings", []))
                warnings.extend(language["warnings"])
                ending = recover_continuity_summary(beat["blocks"])
                if on_checkpoint:
                    on_checkpoint(dict(scene_number=number, route_key=route_key, total=count, completed=i+1, blocks=blocks[:], warnings=warnings[:], ending=ending))
                break
            except ValueError as exc:
                error = str(exc)
                repair_source = raw if cloud and beat is not None and isinstance(raw, str) and error.startswith(("Insufficient dialogue", "Insufficient action", "Insufficient character", "Beat too short", "Scene too short", "Combined scene too short")) else ""
                print(f"[SCREENPLAY ERROR] {error}", flush=True)
        else:
            raise ValueError(f"Scene {number}, beat {i+1}/{count} failed after 3 attempts: {error}")
    scene = validate_screenplay_scene({"heading": heading, "blocks": blocks, "continuity_summary": ending}, requirements, heading, names)
    assessment = assess_scene(scene, words, len(names), mode)
    language = assess_dialogue(scene, project["dialogue_language"])
    scene["quality_metrics"].update({k:v for k,v in assessment.items() if k not in {"warnings","retry"}})
    scene["quality_metrics"]["dialogue_language_check"] = language
    from screenplay.runtime_review import runtime_review
    scene["quality_metrics"]["runtime_review"] = runtime_review(scene["blocks"], seconds)
    scene.update(scene_number=number, title=scene_outline["title"], estimated_duration=seconds, version=1, generation_mode=mode, quality_warnings=list(dict.fromkeys(warnings+assessment["warnings"]+language["warnings"])))
    return scene
