import asyncio
import time

from fastapi import APIRouter, HTTPException

from schemas import SceneRevisionRequest

from screenplay.engine import (
    generate_complete_screenplay
)

from screenplay.revision import (
    revise_screenplay_scene
)

from screenplay.storage import (
    get_screenplay,
    get_scene_history
)

from typing import Literal

from fastapi import Query

from fastapi.responses import Response

from screenplay.formatter import (
    create_screenplay_pdf,
    create_screenplay_filename
)

from screenplay.storage import (
    get_project_data,
    get_screenplay_version,
    get_screenplay_versions
)

from schemas import (
    ManualSceneEditRequest,
    RestoreSceneRequest
)

from screenplay.editor import (
    edit_screenplay_scene,
    restore_scene_version,
    compare_screenplay_versions
)

router = APIRouter(
    prefix="/api/projects",
    tags=["Screenplay Studio"]
)


screenplay_lock = asyncio.Lock()


@router.post("/{project_id}/screenplay/generate")
async def generate_screenplay(project_id: str):
    raise HTTPException(status_code=409, detail="Use the updated Writers Room background generation endpoint.")


@router.get("/{project_id}/screenplay")
async def fetch_screenplay(project_id: str):

    return {
        "status": "success",
        "data": get_screenplay(project_id)
    }


@router.post(
    "/{project_id}/screenplay/scenes/{scene_number}/revise"
)
async def revise_scene(
    project_id: str,
    scene_number: int,
    request: SceneRevisionRequest
):

    if screenplay_lock.locked():

        raise HTTPException(
            status_code=409,
            detail="Another screenplay task is running."
        )

    async with screenplay_lock:

        start = time.perf_counter()

        try:

            result = await revise_screenplay_scene(
                project_id=project_id,
                scene_number=scene_number,
                feedback=request.feedback
            )

            return {
                "status": "success",
                "revised_scene": scene_number,
                "execution_time": round(
                    time.perf_counter() - start,
                    2
                ),
                "data": result
            }

        except HTTPException:

            raise

        except Exception as error:

            raise HTTPException(
                status_code=500,
                detail=str(error)
            )


@router.get(
    "/{project_id}/screenplay/scenes/{scene_number}/history"
)
async def scene_history(
    project_id: str,
    scene_number: int
):

    history = get_scene_history(
        project_id,
        scene_number
    )

    return {
        "status": "success",
        "scene_number": scene_number,
        "total_versions": len(history),
        "data": history
    }

@router.get(
    "/{project_id}/screenplay/versions"
)
async def list_screenplay_versions(
    project_id: str
):

    versions = get_screenplay_versions(
        project_id
    )

    return {
        "status": "success",
        "total": len(versions),
        "data": versions
    }


@router.get(
    "/{project_id}/screenplay/versions/{version}"
)
async def fetch_screenplay_version(
    project_id: str,
    version: int
):

    screenplay = get_screenplay_version(
        project_id,
        version
    )

    return {
        "status": "success",
        "data": screenplay
    }


@router.get(
    "/{project_id}/screenplay/export/pdf"
)
def export_screenplay_pdf(

    project_id: str,

    export_type: Literal[
        "literary",
        "shooting"
    ] = "literary",

    version: int | None = Query(
        default=None,
        ge=1
    ),

    author: str = Query(
        default="",
        max_length=200
    )

):

    try:

        project = get_project_data(
            project_id
        )

        if version is None:

            screenplay = get_screenplay(
                project_id
            )

        else:

            screenplay = get_screenplay_version(
                project_id,
                version
            )

        pdf = create_screenplay_pdf(
            project=project,
            screenplay=screenplay,
            export_type=export_type,
            author=author
        )

        filename = create_screenplay_filename(
            title=project["title"],
            version=screenplay["version"],
            export_type=export_type
        )

        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="{filename}"'
                ),
                "Cache-Control": "no-store"
            }
        )

    except HTTPException:

        raise

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

@router.put(
    "/{project_id}/screenplay/scenes/{scene_number}"
)
async def update_scene_manually(
    project_id: str,
    scene_number: int,
    request: ManualSceneEditRequest
):

    if screenplay_lock.locked():

        raise HTTPException(
            status_code=409,
            detail="Another screenplay task is running."
        )

    async with screenplay_lock:

        result = edit_screenplay_scene(
            project_id=project_id,
            scene_number=scene_number,
            request=request
        )

        return {
            "status": "success",
            "edited_scene": scene_number,
            "data": result
        }


@router.post(
    "/{project_id}/screenplay/scenes/{scene_number}/restore"
)
async def restore_scene(
    project_id: str,
    scene_number: int,
    request: RestoreSceneRequest
):

    if screenplay_lock.locked():

        raise HTTPException(
            status_code=409,
            detail="Another screenplay task is running."
        )

    async with screenplay_lock:

        result = restore_scene_version(
            project_id=project_id,
            scene_number=scene_number,
            target_version=request.version,
            expected_version=request.expected_version
        )

        return {
            "status": "success",
            "restored_scene": scene_number,
            "restored_from_version": request.version,
            "data": result
        }


@router.get(
    "/{project_id}/screenplay/compare"
)
def compare_versions(
    project_id: str,

    from_version: int = Query(
        ...,
        ge=1
    ),

    to_version: int = Query(
        ...,
        ge=1
    )
):

    comparison = compare_screenplay_versions(
        project_id=project_id,
        from_version=from_version,
        to_version=to_version
    )

    return {
        "status": "success",
        "data": comparison
    }

from pydantic import BaseModel, Field
from screenplay.importer import extract_text, parse_import

class ImportScriptRequest(BaseModel):
    filename: str = ''
    encoded: str = ''
    text: str = Field(default='', max_length=500000)

class ImportExportRequest(BaseModel):
    scenes: list[dict]
    author: str = ''
    export_type: Literal['literary','shooting'] = 'literary'

@router.post('/{project_id}/screenplay/import/preview')
def preview_import(project_id: str, request: ImportScriptRequest):
    get_project_data(project_id)
    try:
        text = extract_text(request.filename, request.encoded) if request.encoded else request.text
        scenes, warnings = parse_import(text)
        return {'data': {'scenes': scenes, 'warnings': warnings}}
    except Exception as exc:
        raise HTTPException(422, str(exc))

@router.post('/{project_id}/screenplay/import/pdf')
def export_import(project_id: str, request: ImportExportRequest):
    project = get_project_data(project_id)
    try:
        for i, scene in enumerate(request.scenes, 1):
            scene['scene_number'] = i
            if not scene.get('heading') or not scene.get('blocks'): raise ValueError('Every scene needs a heading and content')
            for block in scene['blocks']:
                if block.get('type') not in {'action','character','dialogue','parenthetical','transition','camera'} or not str(block.get('text','')).strip(): raise ValueError('Invalid or empty block')
        pdf = create_screenplay_pdf(project, {'version': 1, 'scenes': request.scenes}, request.export_type, request.author)
        return Response(pdf, media_type='application/pdf', headers={'Content-Disposition':'attachment; filename="Formatted_Screenplay.pdf"'})
    except Exception as exc:
        raise HTTPException(422, str(exc))

from screenplay.import_review import correct_scene, publish_import
class CorrectionRequest(BaseModel):
    scene: dict
class PublishImportRequest(BaseModel):
    scenes: list[dict]
    expected_version: int = Field(ge=0)
@router.post('/{project_id}/screenplay/import/correct')
async def correct_import(project_id: str, request: CorrectionRequest):
    project=get_project_data(project_id)
    if len(request.scene.get('blocks',[]))>60: raise HTTPException(422,'Correct at most 60 blocks at once.')
    async with screenplay_lock:
        return {'data':await correct_scene(request.scene,project['dialogue_language'])}
@router.post('/{project_id}/screenplay/import/save')
async def save_import(project_id: str, request: PublishImportRequest):
    async with screenplay_lock:
        try: return {'data':publish_import(project_id,request.scenes,request.expected_version)}
        except (ValueError,KeyError,TypeError) as exc: raise HTTPException(422,str(exc))
