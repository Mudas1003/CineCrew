from typing import Literal
from fastapi import APIRouter
from pydantic import BaseModel, Field
from documentation import email_composer as service

router = APIRouter(prefix='/api/projects/{project_id}/emails', tags=['Email Composer'])

class ComposeRequest(BaseModel):
    sender_name: str = Field(default="",max_length=200)
    sender_title: str = Field(default="",max_length=200)
    recipient: str = Field(default='', max_length=200)
    email: str = Field(default='', max_length=320)
    purpose: str = Field(min_length=1,max_length=200)
    tone: Literal['Professional','Formal','Friendly','Concise'] = 'Professional'
    instructions: str = Field(default='',max_length=2000)
    document_ids: list[str] = Field(default_factory=list,max_length=20)

class DraftRequest(ComposeRequest):
    subject: str = Field(min_length=1,max_length=500)
    body: str = Field(min_length=1,max_length=20000)

@router.get('/context')
def email_context(project_id: str):
    _, people, documents, _ = service.context(project_id)
    return {'people':people,'documents':documents}

@router.post('/generate')
async def generate(project_id: str, request: ComposeRequest):
    return await service.compose(project_id,request.model_dump())

@router.get('/drafts')
def list_drafts(project_id: str):
    return service.drafts(project_id)

@router.post('/drafts',status_code=201)
def create_draft(project_id: str, request: DraftRequest):
    return service.save(project_id,request.model_dump())

@router.put('/drafts/{draft_id}')
def update_draft(project_id: str,draft_id: str,request: DraftRequest):
    return service.save(project_id,request.model_dump(),draft_id)

@router.delete('/drafts/{draft_id}')
def delete_draft(project_id: str,draft_id: str):
    return service.delete(project_id,draft_id)
