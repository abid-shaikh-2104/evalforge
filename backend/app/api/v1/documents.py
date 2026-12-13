"""Document endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.api.deps import CurrentUser, DbSession, ExpensiveRateLimit
from app.core.config import get_settings
from app.schemas.document import DocumentChunkRead, DocumentRead
from app.services import documents, identity
from app.storage import get_storage
from app.storage.base import ObjectStorage

router = APIRouter(tags=["documents"])

Storage = Annotated[ObjectStorage, Depends(get_storage)]


@router.post(
    "/projects/{project_id}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    project_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    db: DbSession,
    current_user: CurrentUser,
    storage: Storage,
    _rate: ExpensiveRateLimit,
) -> DocumentRead:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    limit = get_settings().max_upload_bytes
    data = file.file.read(limit + 1)
    document = documents.create_document(
        db,
        project=project,
        filename=file.filename,
        content_type=file.content_type,
        data=data,
        storage=storage,
    )
    return DocumentRead.model_validate(document)


@router.get("/projects/{project_id}/documents", response_model=list[DocumentRead])
def list_documents(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[DocumentRead]:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    items = documents.list_documents(db, project=project)
    return [DocumentRead.model_validate(item) for item in items]


@router.get("/documents/{document_id}", response_model=DocumentRead)
def get_document(
    document_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> DocumentRead:
    document = documents.get_document(db, owner=current_user, document_id=document_id)
    return DocumentRead.model_validate(document)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    storage: Storage,
) -> Response:
    documents.delete_document(db, owner=current_user, document_id=document_id, storage=storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/documents/{document_id}/chunks", response_model=list[DocumentChunkRead])
def list_document_chunks(
    document_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[DocumentChunkRead]:
    chunks = documents.list_chunks(db, owner=current_user, document_id=document_id)
    return [DocumentChunkRead.model_validate(chunk) for chunk in chunks]
