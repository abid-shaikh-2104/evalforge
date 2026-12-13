"""Business logic for users, workspaces, and projects.

Ownership is enforced here so every caller (API, worker, tests) shares the same
authorisation rules. Resources that a user does not own are reported as missing
rather than forbidden, to avoid leaking their existence.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import Project, User, Workspace
from app.services.errors import AuthenticationError, ConflictError, NotFoundError


def _normalise_email(email: str) -> str:
    return email.strip().lower()


# --- Users -----------------------------------------------------------------


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str | None = None,
) -> User:
    normalised = _normalise_email(email)
    existing = db.scalar(select(User).where(User.email == normalised))
    if existing is not None:
        raise ConflictError("Email is already registered")

    user = User(
        email=normalised,
        hashed_password=hash_password(password),
        full_name=full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == _normalise_email(email)))
    if user is None or not verify_password(password, user.hashed_password):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("Account is inactive")
    return user


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User not found")
    return user


# --- Workspaces ------------------------------------------------------------


def _owned_workspace(db: Session, owner: User, workspace_id: uuid.UUID) -> Workspace:
    workspace = db.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_id == owner.id,
        )
    )
    if workspace is None:
        raise NotFoundError("Workspace not found")
    return workspace


def create_workspace(db: Session, *, owner: User, name: str) -> Workspace:
    workspace = Workspace(name=name.strip(), owner_id=owner.id)
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace


def list_workspaces(db: Session, *, owner: User) -> list[Workspace]:
    return list(
        db.scalars(
            select(Workspace)
            .where(Workspace.owner_id == owner.id)
            .order_by(Workspace.created_at.desc())
        )
    )


def get_workspace(db: Session, *, owner: User, workspace_id: uuid.UUID) -> Workspace:
    return _owned_workspace(db, owner, workspace_id)


def update_workspace(
    db: Session,
    *,
    owner: User,
    workspace_id: uuid.UUID,
    name: str | None = None,
) -> Workspace:
    workspace = _owned_workspace(db, owner, workspace_id)
    if name is not None:
        workspace.name = name.strip()
    db.commit()
    db.refresh(workspace)
    return workspace


def delete_workspace(db: Session, *, owner: User, workspace_id: uuid.UUID) -> None:
    workspace = _owned_workspace(db, owner, workspace_id)
    db.delete(workspace)
    db.commit()


# --- Projects --------------------------------------------------------------


def _owned_project(db: Session, owner: User, project_id: uuid.UUID) -> Project:
    project = db.scalar(
        select(Project)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Project.id == project_id, Workspace.owner_id == owner.id)
    )
    if project is None:
        raise NotFoundError("Project not found")
    return project


def create_project(
    db: Session,
    *,
    owner: User,
    workspace_id: uuid.UUID,
    name: str,
    description: str | None = None,
) -> Project:
    workspace = _owned_workspace(db, owner, workspace_id)
    project = Project(
        workspace_id=workspace.id,
        name=name.strip(),
        description=description,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def list_projects(
    db: Session,
    *,
    owner: User,
    workspace_id: uuid.UUID | None = None,
) -> list[Project]:
    statement = (
        select(Project)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Workspace.owner_id == owner.id)
    )
    if workspace_id is not None:
        statement = statement.where(Project.workspace_id == workspace_id)
    statement = statement.order_by(Project.created_at.desc())
    return list(db.scalars(statement))


def get_project(db: Session, *, owner: User, project_id: uuid.UUID) -> Project:
    return _owned_project(db, owner, project_id)


def update_project(
    db: Session,
    *,
    owner: User,
    project_id: uuid.UUID,
    name: str | None = None,
    description: str | None = None,
) -> Project:
    project = _owned_project(db, owner, project_id)
    if name is not None:
        project.name = name.strip()
    if description is not None:
        project.description = description
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, *, owner: User, project_id: uuid.UUID) -> None:
    project = _owned_project(db, owner, project_id)
    db.delete(project)
    db.commit()
