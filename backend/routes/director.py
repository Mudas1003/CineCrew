
from fastapi import APIRouter

from directing.storage import (
    get_director_context,
    get_director_treatment,
    get_director_versions,
    get_director_version
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Director's Desk"]
)


@router.get("/{project_id}/director/context")
async def director_context(project_id: str):

    context = get_director_context(project_id)

    return {
        "status": "success",
        "data": context
    }


@router.get("/{project_id}/director")
async def director_treatment(project_id: str):

    treatment = get_director_treatment(project_id)

    return {
        "status": "success",
        "data": treatment
    }


@router.get("/{project_id}/director/versions")
async def director_versions(project_id: str):

    versions = get_director_versions(project_id)

    return {
        "status": "success",
        "total": len(versions),
        "data": versions
    }


@router.get("/{project_id}/director/versions/{version}")
async def director_version(
    project_id: str,
    version: int
):

    treatment = get_director_version(
        project_id,
        version
    )

    return {
        "status": "success",
        "data": treatment
    }


from pydantic import BaseModel, Field
from fastapi import HTTPException
from fastapi.responses import Response
from directing.revision import update_treatment
from directing.formatter import treatment_pdf

class DirectionEdit(BaseModel):
    expected_version: int
    scene_number: int | None = None
    feedback: str = Field(default='', max_length=8000)
    fields: dict[str,str] | None = None

@router.post('/{project_id}/director/edit')
async def edit_direction(project_id: str, body: DirectionEdit):
    if body.fields is None and not body.feedback.strip(): raise HTTPException(422,'Enter creative feedback.')
    try:
        data = await update_treatment(project_id,body.expected_version,body.scene_number,body.feedback,body.fields)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    return {'status':'success','data':data}

@router.get('/{project_id}/director/export/pdf')
async def export_direction(project_id: str, version: int | None = None, scene_number: int | None = None):
    context = get_director_context(project_id)
    data = get_director_version(project_id,version) if version is not None else get_director_treatment(project_id)
    if not data.get('version'): raise HTTPException(404,'No saved treatment.')
    if scene_number is not None and not any(s['scene_number']==scene_number for s in data['scenes']): raise HTTPException(404,'Scene not found.')
    return Response(treatment_pdf(context['project'],data,scene_number),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="Director_V{data["version"]}'+(f'_Scene{scene_number}' if scene_number is not None else '')+'.pdf"'})
