"""Public demo user lookup and status helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User, Workspace


def get_demo_user(db: Session) -> User | None:
    """Return the seeded demo user, if it exists."""
    settings = get_settings()
    return db.scalar(select(User).where(User.email == settings.demo_email, User.is_demo.is_(True)))


def demo_seeded(db: Session) -> bool:
    """A demo is useful only when the user exists and owns a workspace."""
    user = get_demo_user(db)
    if user is None:
        return False
    return db.scalar(select(Workspace.id).where(Workspace.owner_id == user.id).limit(1)) is not None
