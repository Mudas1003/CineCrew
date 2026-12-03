from fastapi import APIRouter

from producing.storage import (
    get_producer_context,
    get_production_plan,
    get_producer_versions,
    get_producer_version
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Producer's Office"]
)


@router.get("/{project_id}/producer/context")
def producer_context(project_id: str):

    context = get_producer_context(
        project_id
    )

    project = context["project"]
    screenplay = context["screenplay"]
    treatment = context["treatment"]
    cinematography = context["cinematography"]
    department = context["department"]

    return {
        "project_id": project_id,
        "title": project["title"],
        "genre": project["genre"],
        "budget": project["budget"],
        "runtime": project["runtime"],
        "production_type": project["production_type"],

        "screenplay_version": screenplay["version"],
        "director_version": treatment["version"],
        "cinematography_version": cinematography["version"],

        "total_scenes": len(
            screenplay["scenes"]
        ),

        "total_shots": sum(
            len(scene["shots"])
            for scene in cinematography["scenes"]
        ),

        "status": department["status"],
        "current_version": department["current_version"],
        "approved_version": department["approved_version"],

        "unlocked": True
    }


@router.get("/{project_id}/producer")
def production_plan(project_id: str):

    return get_production_plan(
        project_id
    )


@router.get("/{project_id}/producer/versions")
def production_versions(project_id: str):

    return get_producer_versions(
        project_id
    )


@router.get("/{project_id}/producer/versions/{version}")
def production_version(
    project_id: str,
    version: int
):

    return get_producer_version(
        project_id,
        version
    )


@router.get("/{project_id}/producer/review")
def producer_review(project_id: str):
    from core.database import get_db
    from producing.approval import build_review
    with get_db() as db:
        db.execute("BEGIN")
        return build_review(db, project_id)
