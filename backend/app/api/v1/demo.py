"""Public read-only demo session endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, HTTPException, status

from app.api.deps import AuthRateLimit, DbSession
from app.core.config import get_settings
from app.core.security import create_access_token
from app.schemas.auth import DemoSessionResponse, DemoStatusResponse
from app.services import demo

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("", response_model=DemoStatusResponse)
def demo_status(db: DbSession) -> DemoStatusResponse:
    """Public status so the frontend can show or hide the demo entry point."""
    settings = get_settings()
    seeded = settings.demo_enabled and demo.demo_seeded(db)
    if not settings.demo_enabled:
        message = "The public demo is disabled on this deployment."
    elif not seeded:
        message = "Demo data has not been seeded yet."
    else:
        message = "Explore seeded sample data in read-only mode; no account or API key is required."
    return DemoStatusResponse(
        enabled=settings.demo_enabled,
        seeded=seeded,
        read_only=True,
        registration_enabled=settings.allow_registration,
        demo_email=settings.demo_email if seeded else None,
        message=message,
    )


@router.post("/session", response_model=DemoSessionResponse)
def create_demo_session(db: DbSession, _rate: AuthRateLimit) -> DemoSessionResponse:
    """Issue a short-lived, read-only token for the seeded demo user."""
    settings = get_settings()
    if not settings.demo_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The public demo is disabled on this deployment.",
        )

    user = demo.get_demo_user(db)
    if user is None or not demo.demo_seeded(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo data is not available. Run the demo seed task first.",
        )

    token = create_access_token(
        str(user.id),
        expires_delta=timedelta(minutes=settings.demo_token_expire_minutes),
    )
    return DemoSessionResponse(
        access_token=token,
        expires_in=settings.demo_token_expire_minutes * 60,
    )
