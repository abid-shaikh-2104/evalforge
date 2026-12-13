"""Document ingestion: validation, extraction, chunking, and persistence."""

from __future__ import annotations

import logging
import re
import uuid
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.jobs.queue import get_job_queue
from app.models import (
    DOCUMENT_STATUS_FAILED,
    DOCUMENT_STATUS_INDEXED,
    DOCUMENT_STATUS_PENDING,
    DOCUMENT_STATUS_PROCESSING,
    Document,
    DocumentChunk,
    Project,
    User,
    Workspace,
)
from app.providers import get_embedding_provider
from app.services.errors import NotFoundError, PayloadTooLargeError, ValidationError
from app.storage.base import ObjectStorage, StorageError

logger = logging.getLogger(__name__)

PROCESS_DOCUMENT_JOB = "process_document"

_SUPPORTED_EXTENSIONS = {".pdf": "pdf", ".txt": "txt"}


def _sanitise_filename(filename: str | None) -> str:
    name = Path(filename or "").name.strip()
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    name = name.lstrip(".") or "document"
    return name[:255]


def classify_document(filename: str, content_type: str, data: bytes) -> str:
    """Validate an upload and return its kind (``pdf`` or ``txt``)."""
    suffix = Path(filename).suffix.lower()
    kind = _SUPPORTED_EXTENSIONS.get(suffix)
    if kind is None:
        raise ValidationError("Only PDF and TXT files are supported")
    if not data:
        raise ValidationError("File is empty")
    if kind == "pdf":
        if not data.startswith(b"%PDF-"):
            raise ValidationError("File does not look like a valid PDF")
    else:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError("TXT files must be UTF-8 encoded") from exc
    return kind


def extract_text(kind: str, data: bytes) -> str:
    if kind == "txt":
        return data.decode("utf-8")
    try:
        reader = PdfReader(BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # noqa: BLE001 - pypdf raises varied error types
        raise ValidationError("Could not extract text from PDF") from exc
    return "\n\n".join(page for page in pages if page.strip())


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def chunk_text(text: str, *, size: int, overlap: int) -> list[str]:
    if size <= 0:
        raise ValueError("chunk size must be positive")
    if overlap >= size:
        raise ValueError("chunk overlap must be smaller than chunk size")

    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + size, length)
        if end < length:
            window = text[start:end]
            split = window.rfind("\n")
            if split < int(size * 0.6):
                split = window.rfind(" ")
            if split >= int(size * 0.6):
                end = start + split
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks


def _owned_document(db: Session, owner: User, document_id: uuid.UUID) -> Document:
    document = db.scalar(
        select(Document)
        .join(Project, Document.project_id == Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Document.id == document_id, Workspace.owner_id == owner.id)
    )
    if document is None:
        raise NotFoundError("Document not found")
    return document


def create_document(
    db: Session,
    *,
    project: Project,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    storage: ObjectStorage,
) -> Document:
    settings = get_settings()
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLargeError(
            f"File exceeds the {settings.max_upload_bytes} byte upload limit"
        )

    safe_name = _sanitise_filename(filename)
    kind = classify_document(safe_name, content_type or "", data)
    resolved_content_type = content_type or ("application/pdf" if kind == "pdf" else "text/plain")

    document_id = uuid.uuid4()
    storage_key = f"documents/{project.id}/{document_id}/{safe_name}"
    storage.put(storage_key, data, resolved_content_type)

    document = Document(
        id=document_id,
        project_id=project.id,
        filename=safe_name,
        content_type=resolved_content_type,
        size_bytes=len(data),
        storage_key=storage_key,
        status=DOCUMENT_STATUS_PENDING,
    )
    db.add(document)
    db.flush()

    get_job_queue(db).enqueue(
        job_type=PROCESS_DOCUMENT_JOB,
        payload={"document_id": str(document.id)},
        idempotency_key=f"{PROCESS_DOCUMENT_JOB}:{document.id}",
        max_attempts=settings.job_max_attempts,
    )
    db.commit()
    db.refresh(document)
    return document


def list_documents(db: Session, *, project: Project) -> list[Document]:
    return list(
        db.scalars(
            select(Document)
            .where(Document.project_id == project.id)
            .order_by(Document.created_at.desc())
        )
    )


def get_document(db: Session, *, owner: User, document_id: uuid.UUID) -> Document:
    return _owned_document(db, owner, document_id)


def list_chunks(db: Session, *, owner: User, document_id: uuid.UUID) -> list[DocumentChunk]:
    document = _owned_document(db, owner, document_id)
    return list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index)
        )
    )


def delete_document(
    db: Session, *, owner: User, document_id: uuid.UUID, storage: ObjectStorage
) -> None:
    document = _owned_document(db, owner, document_id)
    storage_key = document.storage_key
    db.delete(document)
    db.commit()
    try:
        storage.delete(storage_key)
    except StorageError:
        logger.warning("Could not delete stored object %s", storage_key, exc_info=True)


def process_document(db: Session, *, document_id: uuid.UUID, storage: ObjectStorage) -> None:
    """Process a stored document into chunks. Safe to run more than once."""
    document = db.get(Document, document_id)
    if document is None:
        logger.warning("Document %s no longer exists; skipping", document_id)
        return
    if document.status == DOCUMENT_STATUS_INDEXED:
        return

    document.status = DOCUMENT_STATUS_PROCESSING
    document.error = None
    db.commit()

    try:
        settings = get_settings()
        data = storage.get(document.storage_key)
        kind = classify_document(document.filename, document.content_type, data)
        text = clean_text(extract_text(kind, data))
        if not text:
            raise ValidationError("No extractable text found in document")

        chunks = chunk_text(text, size=settings.chunk_size, overlap=settings.chunk_overlap)
        embeddings = get_embedding_provider().embed(chunks)

        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        for index, (content, embedding) in enumerate(zip(chunks, embeddings, strict=True)):
            db.add(
                DocumentChunk(
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    char_count=len(content),
                    embedding=embedding,
                )
            )
        document.chunk_count = len(chunks)
        document.status = DOCUMENT_STATUS_INDEXED
        document.error = None
        db.commit()
    except Exception as exc:
        db.rollback()
        failed = db.get(Document, document_id)
        if failed is not None:
            failed.status = DOCUMENT_STATUS_FAILED
            failed.error = str(exc)[:1000]
            db.commit()
        raise
