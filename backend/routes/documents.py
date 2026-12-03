
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

from documentation.storage import (
    DOCUMENT_TYPES,
    list_documents,
    get_document,
    create_document,
    update_document,
    get_document_versions,
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Documentation Centre"]
)


class CreateDocumentRequest(BaseModel):

    document_type: Literal[
        "agreement",
        "call_sheet",
        "custom"
    ] = "custom"

    title: str = Field(
        min_length=1,
        max_length=250
    )

    description: str = Field(
        default="",
        max_length=5000
    )

    content: dict[str, Any] = Field(
        default_factory=dict
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):

        value = value.strip()

        if not value:

            raise ValueError(
                "Document title cannot be empty."
            )

        return value


class UpdateDocumentRequest(BaseModel):

    expected_version: int = Field(ge=1)

    title: str = Field(
        min_length=1,
        max_length=250
    )

    content: dict[str, Any]

    feedback: str = Field(
        default="",
        max_length=5000
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):

        value = value.strip()

        if not value:

            raise ValueError(
                "Document title cannot be empty."
            )

        return value


@router.get("/documents/types")
def document_types():

    return {
        "types": DOCUMENT_TYPES
    }


@router.get("/{project_id}/documents")
def documents(project_id: str):

    return list_documents(project_id)


@router.post("/{project_id}/documents", status_code=201)
def add_document(
    project_id: str,
    request: CreateDocumentRequest
):

    return create_document(
        project_id=project_id,
        document_type=request.document_type,
        title=request.title,
        content=request.content,
        description=request.description
    )


@router.get("/{project_id}/documents/{document_id}")
def document_detail(
    project_id: str,
    document_id: str
):

    return get_document(
        project_id,
        document_id
    )


@router.put("/{project_id}/documents/{document_id}")
def edit_document(
    project_id: str,
    document_id: str,
    request: UpdateDocumentRequest
):

    return update_document(
        project_id=project_id,
        document_id=document_id,
        expected_version=request.expected_version,
        title=request.title,
        content=request.content,
        feedback=request.feedback
    )


@router.get(
    "/{project_id}/documents/{document_id}/versions"
)
def document_versions(
    project_id: str,
    document_id: str
):

    return get_document_versions(
        project_id,
        document_id
    )
from documentation.sync import (
    synchronize_documents
)


@router.post("/{project_id}/documents/sync")
def sync_documents(project_id: str):

    return synchronize_documents(project_id)
from fastapi import HTTPException, Request
from fastapi.responses import Response
from core.database import get_db
from documentation.storage import ensure_documentation_unlocked, fetch_document, format_document, save_version
from documentation.reports import sync_reports
from documentation.exporter import render_pdf
import base64
import json
import uuid

@router.post('/{project_id}/documents/reports/sync')
def refresh_reports(project_id: str):
    return sync_reports(project_id)

@router.get('/{project_id}/documents/{document_id}/versions/{version}')
def historical_document(project_id: str, document_id: str, version: int):
    with get_db() as db:
        ensure_documentation_unlocked(db,project_id)
        current=dict(fetch_document(db,project_id,document_id))
        row=db.execute('SELECT * FROM document_versions WHERE document_id=? AND version=?',(document_id,version)).fetchone()
        if not row: raise HTTPException(404,'Version not found')
        current.update(dict(row)); current['id']=document_id
        return format_document(current)

@router.get('/{project_id}/documents/{document_id}/pdf')
def document_pdf(project_id: str, document_id: str, version: int | None=None, download: bool=False):
    doc=get_document(project_id,document_id) if version is None else historical_document(project_id,document_id,version)
    try:
        if doc['origin']=='upload': pdf=base64.b64decode(doc['content']['pdf_base64'])
        else: pdf=render_pdf(doc)
    except (ValueError,KeyError) as exc: raise HTTPException(422,str(exc))
    return Response(pdf,media_type='application/pdf',headers={'Content-Disposition':f'{"attachment" if download else "inline"}; filename="CineCrew_{doc["document_type"]}_V{doc["version"]}.pdf"','X-Content-Type-Options':'nosniff'})

@router.post('/{project_id}/documents/upload',status_code=201)
async def upload_pdf(project_id: str, request: Request, title: str='Uploaded PDF'):
    title=title.strip()
    if not title or len(title)>250: raise HTTPException(422,'Invalid title')
    data=bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>10*1024*1024: raise HTTPException(413,'Maximum PDF size is 10 MB')
    if not data.startswith(b'%PDF-'): raise HTTPException(415,'PDF files only')
    with get_db() as db:
        db.execute('BEGIN IMMEDIATE'); ensure_documentation_unlocked(db,project_id)
        doc_id=str(uuid.uuid4())
        db.execute("INSERT INTO documents(id,project_id,document_type,title,content,origin,status) VALUES(?,?,?,?,?,'upload','draft')",(doc_id,project_id,'custom',title,json.dumps({'pdf_base64':base64.b64encode(data).decode('ascii')})))
        row=fetch_document(db,project_id,doc_id); save_version(db,row)
        return {'id':doc_id,'title':title}

from documentation.agreements import AgreementRequest, save_agreement

@router.post('/{project_id}/documents/agreements/create', status_code=201)
def create_universal_agreement(project_id: str, request: AgreementRequest):
    return save_agreement(project_id, request)

@router.put('/{project_id}/documents/agreements/{document_id}')
def edit_universal_agreement(project_id: str, document_id: str, request: AgreementRequest):
    return save_agreement(project_id, request, document_id)

from documentation.call_sheets import call_sheet_sources

@router.get('/{project_id}/documents/call-sheets/sources')
def call_sheet_source_data(project_id: str):
    return call_sheet_sources(project_id)
