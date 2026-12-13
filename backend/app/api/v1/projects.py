"""Project endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.services import identity

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectRead:
    project = identity.create_project(
        db,
        owner=current_user,
        workspace_id=payload.workspace_id,
        name=payload.name,
        description=payload.description,
    )
    return ProjectRead.model_validate(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(
    db: DbSession,
    current_user: CurrentUser,
    workspace_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[ProjectRead]:
    projects = identity.list_projects(db, owner=current_user, workspace_id=workspace_id)
    return [ProjectRead.model_validate(item) for item in projects]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectRead:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> ProjectRead:
    project = identity.update_project(
        db,
        owner=current_user,
        project_id=project_id,
        name=payload.name,
        description=payload.description,
    )
    return ProjectRead.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> Response:
    identity.delete_project(db, owner=current_user, project_id=project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
