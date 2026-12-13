"""Reusable FastAPI dependencies."""

from __future__ import annotations

import uuid
from math import ceil
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.rate_limit import RateLimiter
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db
from app.models import User
from app.services import identity
from app.services.errors import AuthenticationError

_bearer = HTTPBearer(auto_error=False)

# The demo user may read seeded resources but must never mutate shared data or
# launch cost-bearing jobs.
_DEMO_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    unauthorised = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorised

    try:
        subject = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(subject)
    except (TokenError, ValueError) as exc:
        raise unauthorised from exc

    try:
        user = identity.get_user(db, user_id)
    except AuthenticationError as exc:
        raise unauthorised from exc

    if user.is_demo and request.method.upper() not in _DEMO_SAFE_METHODS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The public demo is read-only. Create a private account to make changes.",
        )
    return user


DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def _enforce(limiter: RateLimiter, key: str, message: str) -> None:
    retry_after = limiter.hit(key)
    if retry_after is None:
        return
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=message,
        headers={"Retry-After": str(max(1, ceil(retry_after)))},
    )


def auth_rate_limit(request: Request) -> None:
    """Limit registration/login attempts per client address."""
    limiter: RateLimiter = request.app.state.auth_rate_limiter
    client = request.client.host if request.client else "unknown"
    _enforce(limiter, f"auth:{client}", "Too many authentication attempts. Try again later.")


def expensive_rate_limit(request: Request, current_user: CurrentUser) -> None:
    """Limit cost-bearing operations per authenticated user."""
    limiter: RateLimiter = request.app.state.expensive_rate_limiter
    _enforce(
        limiter,
        f"expensive:{current_user.id}",
        "Too many requests for this operation. Try again later.",
    )


AuthRateLimit = Annotated[None, Depends(auth_rate_limit)]
ExpensiveRateLimit = Annotated[None, Depends(expensive_rate_limit)]
