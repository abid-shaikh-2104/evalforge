"""Health check endpoint."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app import __version__
from app.core.config import get_settings
from app.db.session import check_database_health

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthChecks(BaseModel):
    database: str
    pgvector: bool


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    version: str
    checks: HealthChecks


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
def health(response: Response) -> HealthResponse:
    """Report application and dependency health.

    Returns 200 when the database is reachable and pgvector is installed,
    503 otherwise. Error details are deliberately not exposed.
    """
    settings = get_settings()
    try:
        checks = check_database_health()
    except Exception:  # noqa: BLE001 - translated into a sanitised response
        logger.exception("Database health check failed")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="unhealthy",
            app=settings.app_name,
            environment=settings.environment,
            version=__version__,
            checks=HealthChecks(database="unreachable", pgvector=False),
        )

    healthy = bool(checks.get("pgvector"))
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if healthy else "degraded",
        app=settings.app_name,
        environment=settings.environment,
        version=__version__,
        checks=HealthChecks(
            database=str(checks.get("database", "unknown")),
            pgvector=healthy,
        ),
    )
