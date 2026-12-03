"""Compact prior scene context without altering stored screenplay scenes."""

def compact_previous_scenes(scenes):
    result = []
    for scene in (scenes or [])[-2:]:
        if not isinstance(scene, dict):
            result.append(scene)
            continue
        summary = scene.get("continuity_summary")
        if not isinstance(summary, str) or not summary.strip():
            result.append(scene)
            continue
        item = {k: scene[k] for k in ("scene_number", "title", "heading", "continuity_summary") if k in scene}
        blocks = scene.get("blocks", [])
        if isinstance(blocks, list):
            item["closing_blocks"] = blocks[-4:]
        result.append(item)
    return result
