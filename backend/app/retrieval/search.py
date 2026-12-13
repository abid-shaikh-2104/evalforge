"""Vector similarity search over embedded document chunks."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DOCUMENT_STATUS_INDEXED,
    Document,
    DocumentChunk,
    Project,
    User,
    Workspace,
)


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    content: str
    score: float


def search_similar_chunks(
    db: Session,
    *,
    owner: User,
    project_id: uuid.UUID,
    query_embedding: list[float],
    top_k: int,
) -> list[RetrievedChunk]:
    """Return the most similar chunks in a project, highest cosine similarity first."""
    distance = DocumentChunk.embedding.cosine_distance(query_embedding).label("distance")
    rows = db.execute(
        select(DocumentChunk, Document.filename, distance)
        .join(Document, DocumentChunk.document_id == Document.id)
        .join(Project, Document.project_id == Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(
            Project.id == project_id,
            Workspace.owner_id == owner.id,
            Document.status == DOCUMENT_STATUS_INDEXED,
            DocumentChunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(top_k)
    ).all()

    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            filename=filename,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            score=1.0 - float(raw_distance),
        )
        for chunk, filename, raw_distance in rows
    ]
