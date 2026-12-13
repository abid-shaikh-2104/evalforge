"""Workspace endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.workspace import WorkspaceCreate, WorkspaceRead, WorkspaceUpdate
from app.services import identity

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    db: DbSession,
    current_user: CurrentUser,
) -> WorkspaceRead:
    workspace = identity.create_workspace(db, owner=current_user, name=payload.name)
    return WorkspaceRead.model_validate(workspace)


@router.get("", response_model=list[WorkspaceRead])
def list_workspaces(db: DbSession, current_user: CurrentUser) -> list[WorkspaceRead]:
    workspaces = identity.list_workspaces(db, owner=current_user)
    return [WorkspaceRead.model_validate(item) for item in workspaces]


@router.get("/{workspace_id}", response_model=WorkspaceRead)
def get_workspace(
    workspace_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> WorkspaceRead:
    workspace = identity.get_workspace(db, owner=current_user, workspace_id=workspace_id)
    return WorkspaceRead.model_validate(workspace)


@router.patch("/{workspace_id}", response_model=WorkspaceRead)
def update_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> WorkspaceRead:
    workspace = identity.update_workspace(
        db, owner=current_user, workspace_id=workspace_id, name=payload.name
    )
    return WorkspaceRead.model_validate(workspace)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> Response:
    identity.delete_workspace(db, owner=current_user, workspace_id=workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
