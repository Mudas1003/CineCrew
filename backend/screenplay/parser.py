
import re


BLOCK_MARKERS = {
    "A": "action",
    "C": "character",
    "D": "dialogue",
    "P": "parenthetical",
    "M": "camera",
    "T": "transition"
}


def build_continuity_summary(blocks):

    events = []

    for block in blocks:

        if block["type"] in ("action", "dialogue"):

            text = block["text"].strip()

            if text:
                events.append(text)

    if not events:
        raise ValueError("No usable dramatic content.")

    return " ".join(events[-4:])[:1000]


def parse_screenplay_markup(raw_text, heading):

    if not isinstance(raw_text, str):
        raise ValueError("Screenplay must be text.")

    blocks = []
    continuity_summary = ""
    completed = False
    warnings = []

    for raw_line in raw_text.splitlines():

        line = raw_line.strip()

        if not line or line.startswith("```"):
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

            if blocks and not continuity_summary:

                if blocks[-1]["type"] in (
                    "action", "dialogue"
                ):
                    blocks[-1]["text"] += " " + line
                    continue

            raise ValueError(
                f"Invalid screenplay line: {line[:100]}"
            )

        marker, content = match.groups()

        marker = marker.upper()
        content = content.strip()

        if not content:
            continue

        if marker == "S":

            continuity_summary = content
            continue

        block_type = BLOCK_MARKERS[marker]

        if block_type == "character":
            content = content.upper()

        elif block_type == "parenthetical":
            content = content.strip("()")

        blocks.append({
            "type": block_type,
            "text": content
        })

    if not completed:

        raise ValueError(
            "Screenplay scene is incomplete."
        )

    if not blocks:

        raise ValueError(
            "No screenplay blocks generated."
        )

    if not continuity_summary:

        continuity_summary = build_continuity_summary(
            blocks
        )

        warnings.append(
            "Continuity summary recovered from scene content."
        )

    return {
        "heading": heading.strip().upper(),
        "blocks": blocks,
        "continuity_summary": continuity_summary,
        "quality_warnings": warnings
    }
