
import re

def normalize_generated_markup(raw, heading, allowed_characters=None):
    """Normalize explicit screenplay cues without inventing dialogue or endings."""
    if not isinstance(raw, str):
        raise ValueError("Screenplay response must be text.")
    names = {str(n).strip().upper() for n in (allowed_characters or [])}
    output, warnings = [], []
    active = False
    blank = True
    finished = False
    def clean(s):
        return re.sub(r"\*\*|__", "", s.strip()).strip()
    def slug(s):
        return re.sub(r"\s+", " ", s.upper().replace("–", "-").replace("—", "-")).strip()
    def cue(s):
        return re.sub(r"\s*\((?:CONT['’]?D|V\.O\.|O\.S\.)\)\s*$", "", s, flags=re.I).strip().upper()
    for original in raw.splitlines():
        line = clean(original)
        if not line:
            blank = True
            continue
        if line.startswith("```"):
            continue
        if finished:
            raise ValueError("Unexpected content after END_SCENE.")
        if line.upper().rstrip(".") == "END_SCENE":
            output.append("END_SCENE")
            finished = True
            continue
        if re.match(r"^(?:INT\.?\s*/\s*EXT\.?|EXT\.?\s*/\s*INT\.?|INT\.|EXT\.|I/E\.)\s+", line, re.I):
            if slug(line) != slug(heading):
                raise ValueError("Unexpected scene heading: " + line[:100])
            if output:
                raise ValueError("Unexpected additional scene heading.")
            warnings.append("Removed redundant planned scene heading.")
            continue
        marker = re.match(r"^([ACDPMTS])\s*:\s*(.*)$", line, re.I)
        if marker:
            m, content = marker.groups()
            m = m.upper()
            if m == "C" and cue(content) in names:
                content = cue(content)
            output.append(f"{m}: {content}")
            active = m in {"C", "P", "D"}
            blank = False
            continue
        if output and output[-1].startswith("S:"):
            raise ValueError("Unexpected text after continuity summary.")
        name, sep, dialogue = line.partition(":")
        if names and cue(name) in names and (sep or line == line.upper()):
            output.append("C: " + cue(name))
            if sep and dialogue.strip():
                output.append("D: " + dialogue.strip())
            active = True
        elif active and line.startswith("(") and line.endswith(")"):
            output.append("P: " + line[1:-1])
        elif active and output[-1].startswith(("C:", "P:")):
            output.append("D: " + line)
        elif active and not blank and output[-1].startswith("D:"):
            output[-1] += " " + line
        elif re.fullmatch(r"(?:CUT TO:|FADE OUT\.?|DISSOLVE TO:|FADE IN:)", line, re.I):
            output.append("T: " + line)
            active = False
        elif not active or blank:
            # Only recover clearly recognizable action; ambiguous prose is rejected.
            if re.search(r"\b(looks|turns|stops|walks|sits|stands|smiles|takes|places|opens|closes|nods|pauses|reaches|steps|glances|leaves|enters|waits|holds|moves|pulls|pushes|picks|puts|watches|checks|sets|raises|lowers|laughs|leans|stares|grabs|slides|sips|freezes|arrives|notices|shakes|points|drops|is|are)\b", line) and not line.isupper():
                output.append("A: " + line)
                active = False
            else:
                raise ValueError("Ambiguous unmarked screenplay line: " + line[:100])
        else:
            raise ValueError("Ambiguous unmarked screenplay line: " + line[:100])
        warnings.append("Normalized conventional screenplay formatting; review.")
        blank = False
    return "\n".join(output), list(dict.fromkeys(warnings))
