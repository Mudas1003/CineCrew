
import json

from copy import deepcopy
from difflib import SequenceMatcher

from fastapi import HTTPException

from core.database import get_db

from screenplay.writer import (
    validate_screenplay_scene
)

from screenplay.storage import (
    get_screenplay,
    get_screenplay_version,
    save_scene_revision
)


def find_scene(screenplay, scene_number):

    for scene in screenplay["scenes"]:

        if scene["scene_number"] == scene_number:

            return scene

    raise HTTPException(
        status_code=404,
        detail="Scene not found."
    )


def verify_expected_version(
    screenplay,
    expected_version
):

    if screenplay["version"] != expected_version:

        raise HTTPException(
            status_code=409,
            detail=(
                "A newer screenplay version exists. "
                "Refresh the editor before saving."
            )
        )


def validate_manual_scene(scene):

    try:

        # Manual editing does not enforce the AI's
        # minimum dialogue or word-count requirements.
        # This allows silent scenes and creative freedom.

        return validate_screenplay_scene(scene)

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )


def edit_screenplay_scene(
    project_id,
    scene_number,
    request
):

    screenplay = get_screenplay(
        project_id
    )

    verify_expected_version(
        screenplay,
        request.expected_version
    )

    original = find_scene(
        screenplay,
        scene_number
    )

    revised = deepcopy(original)

    revised["heading"] = (
        request.heading.strip().upper()
    )

    revised["blocks"] = [
        block.model_dump()
        for block in request.blocks
    ]

    revised["continuity_summary"] = (
        request.continuity_summary.strip()
    )

    revised["estimated_duration"] = (
        request.estimated_duration
    )

    revised = validate_manual_scene(
        revised
    )

    editable_fields = [
        "heading",
        "blocks",
        "continuity_summary",
        "estimated_duration"
    ]

    has_changes = any(
        revised.get(field) != original.get(field)
        for field in editable_fields
    )

    if not has_changes:

        return {
            **screenplay,
            "message": "No changes detected."
        }

    return save_scene_revision(
        project_id=project_id,
        scene_number=scene_number,
        revised_scene=revised,
        feedback=request.feedback,
        expected_version=request.expected_version
    )


def restore_scene_version(
    project_id,
    scene_number,
    target_version,
    expected_version
):

    screenplay = get_screenplay(
        project_id
    )

    verify_expected_version(
        screenplay,
        expected_version
    )

    current_scene = find_scene(
        screenplay,
        scene_number
    )

    if current_scene["version"] == target_version:

        raise HTTPException(
            status_code=409,
            detail="This scene version is already active."
        )

    with get_db() as db:

        record = db.execute(
            """
            SELECT *
            FROM scene_revisions
            WHERE scene_id = ?
            AND version = ?
            """,
            (
                current_scene["id"],
                target_version
            )
        ).fetchone()

        if not record:

            raise HTTPException(
                status_code=404,
                detail="Scene version not found."
            )

        restored = json.loads(
            record["content"]
        )

    restored = validate_manual_scene(
        restored
    )

    return save_scene_revision(
        project_id=project_id,
        scene_number=scene_number,
        revised_scene=restored,
        feedback=(
            f"Restored Scene {scene_number} "
            f"from version {target_version}"
        ),
        expected_version=expected_version
    )


def block_key(block):

    return (
        block["type"],
        block["text"]
    )


def compare_scene_blocks(
    old_blocks,
    new_blocks
):

    matcher = SequenceMatcher(
        None,
        [
            block_key(block)
            for block in old_blocks
        ],
        [
            block_key(block)
            for block in new_blocks
        ],
        autojunk=False
    )

    changes = []

    for tag, i1, i2, j1, j2 in (
        matcher.get_opcodes()
    ):

        if tag == "equal":
            continue

        change_type = {
            "replace": "modified",
            "delete": "removed",
            "insert": "added"
        }[tag]

        changes.append({
            "type": change_type,
            "old_start": i1,
            "new_start": j1,
            "old_blocks": old_blocks[i1:i2],
            "new_blocks": new_blocks[j1:j2]
        })

    return changes


def compare_screenplay_versions(
    project_id,
    from_version,
    to_version
):

    old = get_screenplay_version(
        project_id,
        from_version
    )

    new = get_screenplay_version(
        project_id,
        to_version
    )

    old_scenes = {
        scene["id"]: scene
        for scene in old["scenes"]
    }

    new_scenes = {
        scene["id"]: scene
        for scene in new["scenes"]
    }

    scene_ids = (
        old_scenes.keys()
        | new_scenes.keys()
    )

    comparison = []

    for scene_id in scene_ids:

        before = old_scenes.get(scene_id)

        after = new_scenes.get(scene_id)

        if before is None:

            comparison.append({
                "scene_id": scene_id,
                "scene_number": after["scene_number"],
                "status": "added",
                "after": after
            })

            continue

        if after is None:

            comparison.append({
                "scene_id": scene_id,
                "scene_number": before["scene_number"],
                "status": "removed",
                "before": before
            })

            continue

        block_changes = compare_scene_blocks(
            before["blocks"],
            after["blocks"]
        )

        metadata_changes = {}

        for field in [
            "heading",
            "title",
            "scene_number",
            "estimated_duration",
            "continuity_summary"
        ]:

            if before.get(field) != after.get(field):

                metadata_changes[field] = {
                    "before": before.get(field),
                    "after": after.get(field)
                }

        changed = bool(
            block_changes or metadata_changes
        )

        comparison.append({
            "scene_id": scene_id,
            "scene_number": after["scene_number"],
            "title": after.get("title", ""),
            "status": (
                "modified"
                if changed
                else "unchanged"
            ),
            "old_version": before["version"],
            "new_version": after["version"],
            "metadata_changes": metadata_changes,
            "block_changes": block_changes
        })

    comparison.sort(
        key=lambda scene: scene["scene_number"]
    )

    return {
        "from_version": from_version,
        "to_version": to_version,

        "summary": {
            "total_scenes": len(comparison),

            "modified": sum(
                scene["status"] == "modified"
                for scene in comparison
            ),

            "unchanged": sum(
                scene["status"] == "unchanged"
                for scene in comparison
            ),

            "added": sum(
                scene["status"] == "added"
                for scene in comparison
            ),

            "removed": sum(
                scene["status"] == "removed"
                for scene in comparison
            )
        },

        "scenes": comparison
    }
