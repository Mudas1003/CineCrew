
from copy import deepcopy

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from cinematography.storage import (
    get_cinematography_context,
    get_cinematography,
    save_cinematography,
    get_cinematography_versions,
    get_cinematography_version
)

from cinematography.technical_plan import (
    generate_technical_plan
)

from cinematography.shotlist import (
    extract_screenplay_blocks,
    resolve_dialogue
)

from core.database import get_db

router = APIRouter(
    prefix="/api/projects",
    tags=["Cinematography"]
)


class ShotUpdateRequest(BaseModel):

    expected_version: int = Field(ge=1)

    shot_size: str = Field(min_length=1, max_length=200)
    camera: str = Field(min_length=1, max_length=200)
    style: str = Field(min_length=1, max_length=500)
    characters: str = Field(max_length=2000)
    props: str = Field(max_length=2000)
    action: str = Field(min_length=1, max_length=5000)
    blocking: str = Field(min_length=1, max_length=5000)

    dialogue_refs: list[int] = Field(default_factory=list)


def get_editable_plan(project_id):

    context = get_cinematography_context(project_id)
    result = get_cinematography(project_id)

    if not result["version"]:

        raise HTTPException(
            409, "Generate a shot list first."
        )

    if result["status"] == "approved":

        raise HTTPException(
            409, "Approved cinematography cannot be edited."
        )

    if (
        result.get("source_screenplay_version")
        != context["screenplay"]["version"]
        or result.get("source_director_version")
        != context["treatment"]["version"]
    ):

        raise HTTPException(
            409, "Shot list is outdated. Generate a new version."
        )

    return context, result


@router.get("/{project_id}/cinematography")
async def read_cinematography(project_id: str):

    return {
        "status": "success",
        "data": get_cinematography(project_id)
    }


@router.get("/{project_id}/cinematography/versions")
async def read_versions(project_id: str):

    return {
        "status": "success",
        "data": get_cinematography_versions(project_id)
    }


@router.get(
    "/{project_id}/cinematography/versions/{version}"
)
async def read_version(project_id: str, version: int):

    return {
        "status": "success",
        "data": get_cinematography_version(
            project_id, version
        )
    }


@router.post(
    "/{project_id}/cinematography/technical-plan"
)
async def create_technical_plan(project_id: str):

    context, result = get_editable_plan(project_id)

    from screenplay.jobs import tasks as screenplay_tasks
    from directing.jobs import tasks as director_tasks
    from cinematography.jobs import tasks as camera_tasks

    for group in [
        screenplay_tasks,
        director_tasks,
        camera_tasks
    ]:

        if any(not task.done() for task in group.values()):

            raise HTTPException(
                409, "Another AI generation is running."
            )

    try:

        technical_plan = await generate_technical_plan(
            project=context["project"],
            treatment=context["treatment"],
            scenes=result["scenes"]
        )

        saved = save_cinematography(
            project_id=project_id,
            screenplay_version=result[
                "source_screenplay_version"
            ],
            director_version=result[
                "source_director_version"
            ],
            scenes=result["scenes"],
            expected_version=result["version"],
            feedback="Technical cinematography plan generated",
            technical_plan=technical_plan
        )

        return {
            "status": "success",
            "data": saved
        }

    except ValueError as exc:

        raise HTTPException(
            422, str(exc)
        )


@router.put(
    "/{project_id}/cinematography/scenes/"
    "{scene_number}/shots/{shot_id}"
)
async def update_shot(
    project_id: str,
    scene_number: int,
    shot_id: str,
    request: ShotUpdateRequest
):

    context, result = get_editable_plan(project_id)

    if result["version"] != request.expected_version:

        raise HTTPException(
            409, "Shot list version is outdated."
        )

    scenes = deepcopy(result["scenes"])

    scene = next(
        (
            item for item in scenes
            if item["scene_number"] == scene_number
        ),
        None
    )

    if not scene:

        raise HTTPException(
            404, "Scene not found."
        )

    shot = next(
        (
            item for item in scene["shots"]
            if item["id"] == shot_id
        ),
        None
    )

    if not shot:

        raise HTTPException(
            404, "Shot not found."
        )

    screenplay_scene = next(
        (
            item
            for item in context["screenplay"]["scenes"]
            if item["scene_number"] == scene_number
        ),
        None
    )

    if not screenplay_scene:

        raise HTTPException(
            409, "Source screenplay scene not found."
        )

    blocks = extract_screenplay_blocks(
        screenplay_scene
    )

    refs = list(dict.fromkeys(
        request.dialogue_refs
    ))

    try:

        dialogue = resolve_dialogue(
            refs, blocks
        )

    except ValueError as exc:

        raise HTTPException(
            422, str(exc)
        )

    updates = request.model_dump(
        exclude={
            "expected_version",
            "dialogue_refs"
        }
    )

    for field, value in updates.items():

        value = value.strip()

        if not value:

            if field in {"characters", "props"}:
                value = "—"
            else:
                raise HTTPException(
                    422, f"{field} cannot be empty."
                )

        shot[field] = value

    shot["dialogue_refs"] = refs
    shot["dialogue"] = dialogue

    shot["version"] = shot.get("version", 1) + 1

    required_dialogue = {
        block["block_id"]
        for block in blocks
        if block["type"] == "dialogue"
    }

    covered_dialogue = {
        ref
        for item in scene["shots"]
        for ref in item.get("dialogue_refs", [])
    }

    missing = required_dialogue - covered_dialogue

    if missing:

        raise HTTPException(
            422,
            f"Uncovered screenplay dialogue: {sorted(missing)}"
        )

    scene["version"] = scene.get("version", 1) + 1

    saved = save_cinematography(
        project_id=project_id,
        screenplay_version=result[
            "source_screenplay_version"
        ],
        director_version=result[
            "source_director_version"
        ],
        scenes=scenes,
        expected_version=result["version"],
        feedback=f"Edited shot {shot_id} in scene {scene_number}",
        technical_plan=result.get("technical_plan", {})
    )

    return {
        "status": "success",
        "message": "Shot updated successfully.",
        "data": saved
    }


from fastapi.responses import StreamingResponse

from cinematography.revision import revise_shot
from cinematography.exporter import export_shotlist_pdf


class ShotRevisionRequest(BaseModel):

    expected_version: int = Field(ge=1)

    feedback: str = Field(
        min_length=1,
        max_length=5000
    )


@router.post(
    "/{project_id}/cinematography/scenes/"
    "{scene_number}/shots/{shot_id}/revise"
)
async def revise_individual_shot(
    project_id: str,
    scene_number: int,
    shot_id: str,
    request: ShotRevisionRequest
):

    context, result = get_editable_plan(project_id)

    if result["version"] != request.expected_version:

        raise HTTPException(
            409, "Shot list version is outdated."
        )

    from screenplay.jobs import tasks as screenplay_tasks
    from directing.jobs import tasks as director_tasks
    from cinematography.jobs import tasks as camera_tasks

    for group in [
        screenplay_tasks,
        director_tasks,
        camera_tasks
    ]:

        if any(not task.done() for task in group.values()):

            raise HTTPException(
                409, "Another AI generation is running."
            )

    scene = next(
        (
            item for item in result["scenes"]
            if item["scene_number"] == scene_number
        ),
        None
    )

    if not scene:

        raise HTTPException(
            404, "Scene not found."
        )

    shots = scene["shots"]

    index = next(
        (
            i for i, shot in enumerate(shots)
            if shot["id"] == shot_id
        ),
        None
    )

    if index is None:

        raise HTTPException(
            404, "Shot not found."
        )

    shot = shots[index]

    screenplay_scene = next(
        (
            item
            for item in context["screenplay"]["scenes"]
            if item["scene_number"] == scene_number
        ),
        None
    )

    if screenplay_scene is None:

        raise HTTPException(
            409, "Source screenplay scene not found."
        )

    direction = next(
        (
            item
            for item in context["treatment"]["scenes"]
            if item["scene_number"] == scene_number
        ),
        {}
    )

    try:

        revised = await revise_shot(
            project=context["project"],
            scene=screenplay_scene,
            shot=shot,
            direction=direction,
            feedback=request.feedback,
            previous_shot=(
                shots[index - 1]
                if index > 0
                else None
            ),
            next_shot=(
                shots[index + 1]
                if index + 1 < len(shots)
                else None
            )
        )

        update_request = ShotUpdateRequest(
            expected_version=request.expected_version,
            dialogue_refs=shot.get("dialogue_refs", []),
            **revised
        )

        return await update_shot(
            project_id=project_id,
            scene_number=scene_number,
            shot_id=shot_id,
            request=update_request
        )

    except ValueError as exc:

        raise HTTPException(
            422, str(exc)
        )


@router.get(
    "/{project_id}/cinematography/export/pdf"
)
async def download_shotlist_pdf(project_id: str):

    with get_db() as db:

        record = db.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if not record:

            raise HTTPException(
                404, "Production not found."
            )

        project = dict(record)

    result = get_cinematography(project_id)

    if not result.get("scenes"):

        raise HTTPException(
            409, "Generate a shot list first."
        )

    pdf = export_shotlist_pdf(
        project,
        result
    )

    return StreamingResponse(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                "attachment; filename="
                f"CineCrew_ShotList_V{result['version']}.pdf"
            )
        }
    )


import uuid
from typing import Literal

class ShotOperation(BaseModel):
    expected_version: int = Field(ge=1)
    operation: Literal["add", "duplicate", "delete", "up", "down"]
    shot_id: str | None = None

@router.post("/{project_id}/cinematography/scenes/{scene_number}/operations")
async def shot_operation(project_id: str, scene_number: int, request: ShotOperation):
    context, result = get_editable_plan(project_id)
    if result["version"] != request.expected_version:
        raise HTTPException(409, "Version changed. Refresh first.")
    scenes = deepcopy(result["scenes"])
    scene = next((s for s in scenes if s["scene_number"] == scene_number), None)
    if scene is None:
        raise HTTPException(404, "Scene not found.")
    shots = scene["shots"]
    i = next((i for i,s in enumerate(shots) if s["id"] == request.shot_id), None)
    op = request.operation
    if op != "add" and i is None:
        raise HTTPException(404, "Shot not found.")
    if op == "add":
        shots.append(dict(id=str(uuid.uuid4()), scene_number=scene_number, version=1,
            shot_size="Medium Shot", camera="Static", style="Eye Level", characters="—",
            props="—", action="Describe visible action", blocking="Describe actor positions",
            dialogue_refs=[], dialogue="—"))
    elif op == "duplicate":
        copy = deepcopy(shots[i]); copy.update(id=str(uuid.uuid4()), version=1)
        shots.insert(i+1, copy)
    elif op == "delete":
        if len(shots) == 1:
            raise HTTPException(422, "A scene must retain at least one shot.")
        shots.pop(i)
    else:
        j = i + (-1 if op == "up" else 1)
        if not 0 <= j < len(shots):
            raise HTTPException(422, "Shot is already at the boundary.")
        shots[i], shots[j] = shots[j], shots[i]
    source = next(s for s in context["screenplay"]["scenes"] if s["scene_number"] == scene_number)
    blocks = extract_screenplay_blocks(source)
    required = {b["block_id"] for b in blocks if b["type"] == "dialogue"}
    covered = set()
    for n, shot in enumerate(shots, 1):
        refs = shot.get("dialogue_refs", [])
        try:
            shot["dialogue"] = resolve_dialogue(refs, blocks)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        covered.update(refs)
        shot["shot_number"] = n
    if required - covered:
        raise HTTPException(422, "Operation would remove required screenplay dialogue.")
    scene["total_shots"] = len(shots)
    scene["version"] = scene.get("version", 1) + 1
    return {"status":"success", "data": save_cinematography(project_id,
        result["source_screenplay_version"], result["source_director_version"], scenes,
        result["version"], feedback=f"{op} shot in scene {scene_number}",
        technical_plan=result.get("technical_plan", {}))}

class LightingObject(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    kind: Literal["actor", "camera", "key", "fill", "practical", "reflector", "furniture", "window"]
    label: str = Field(min_length=1, max_length=100)
    x: float = Field(ge=25, le=615)
    y: float = Field(ge=25, le=375)
    angle: float = Field(ge=0, le=360)

class LightingUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    objects: list[LightingObject] = Field(max_length=60)

@router.put("/{project_id}/cinematography/scenes/{scene_number}/lighting")
async def save_lighting(project_id: str, scene_number: int, request: LightingUpdate):
    context, result = get_editable_plan(project_id)
    if result["version"] != request.expected_version:
        raise HTTPException(409, "Version changed. Refresh first.")
    scenes = deepcopy(result["scenes"])
    scene = next((s for s in scenes if s["scene_number"] == scene_number), None)
    if scene is None:
        raise HTTPException(404, "Scene not found.")
    if len({o.id for o in request.objects}) != len(request.objects):
        raise HTTPException(422, "Duplicate object IDs.")
    scene["lighting_layout"] = [o.model_dump() for o in request.objects]
    scene["version"] = scene.get("version", 1) + 1
    return {"status":"success", "data": save_cinematography(project_id,
        result["source_screenplay_version"], result["source_director_version"], scenes,
        result["version"], feedback=f"Lighting layout edited for scene {scene_number}",
        technical_plan=result.get("technical_plan", {}))}


from cinematography.technical_plan import TECHNICAL_FIELDS
from cinematography.shotlist import generate_scene_shotlist
from cinematography.treatment_export import export_treatment

class TechnicalEdit(BaseModel):
    expected_version: int = Field(ge=1)
    fields: dict[str,str]

@router.put("/{project_id}/cinematography/technical-plan")
async def edit_technical(project_id: str, request: TechnicalEdit):
    context, result = get_editable_plan(project_id)
    if result['version'] != request.expected_version:
        raise HTTPException(409, 'Version changed. Refresh first.')
    technical = dict(result.get('technical_plan', {}))
    for key,value in request.fields.items():
        if key not in TECHNICAL_FIELDS or not value.strip() or len(value)>5000:
            raise HTTPException(422, f'Invalid technical field: {key}')
        technical[key]=value.strip()
    return {'status':'success','data':save_cinematography(project_id,result['source_screenplay_version'],result['source_director_version'],result['scenes'],result['version'],feedback='Technical recommendations edited',technical_plan=technical)}

@router.post("/{project_id}/cinematography/scenes/{scene_number}/revise")
async def revise_scene_plan(project_id: str, scene_number: int, request: ShotRevisionRequest):
    context,result=get_editable_plan(project_id)
    if result['version']!=request.expected_version: raise HTTPException(409,'Version changed. Refresh first.')
    from screenplay.jobs import tasks as st
    from directing.jobs import tasks as dt
    from cinematography.jobs import tasks as ct
    if any(not t.done() for group in (st,dt,ct) for t in group.values()): raise HTTPException(409,'Another generation is running.')
    scenes=deepcopy(result['scenes'])
    index=next((i for i,s in enumerate(scenes) if s['scene_number']==scene_number),None)
    if index is None: raise HTTPException(404,'Scene not found.')
    source=next(s for s in context['screenplay']['scenes'] if s['scene_number']==scene_number)
    direction=next(s for s in context['treatment']['scenes'] if s['scene_number']==scene_number)
    try:
        revised=await generate_scene_shotlist(context['project'],source,direction,context['treatment'].get('vision',{}),feedback=request.feedback)
        revised['version']=scenes[index].get('version',1)+1
        # Layout belongs to the old coverage; retain it as a conceptual starting point.
        if 'lighting_layout' in scenes[index]: revised['lighting_layout']=scenes[index]['lighting_layout']
        scenes[index]=revised
        return {'status':'success','data':save_cinematography(project_id,result['source_screenplay_version'],result['source_director_version'],scenes,result['version'],feedback=f'Revised scene {scene_number}',technical_plan=result.get('technical_plan',{}))}
    except ValueError as exc: raise HTTPException(422,str(exc))

@router.get("/{project_id}/cinematography/export/treatment")
async def download_treatment(project_id: str, version: int | None = None, scene_number: int | None = None):
    plan=get_cinematography_version(project_id,version) if version is not None else get_cinematography(project_id)
    if not plan.get('version'): raise HTTPException(404,'No treatment.')
    if scene_number is not None and not any(s['scene_number']==scene_number and s.get('lighting_layout') for s in plan['scenes']): raise HTTPException(404,'Save a lighting layout first.')
    with get_db() as db:
        project=db.execute('SELECT title FROM projects WHERE id=?',(project_id,)).fetchone()
    if not project: raise HTTPException(404,'Project not found.')
    return StreamingResponse(export_treatment(project['title'],plan,scene_number),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="Cinematography-V{plan["version"]}.pdf"'})
