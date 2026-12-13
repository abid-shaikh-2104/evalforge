"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.core.rate_limit import RateLimiter
from app.services.errors import AppError

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting %s (environment=%s, debug=%s)",
            settings.app_name,
            settings.environment,
            settings.debug,
        )
        if settings.seed_demo_on_startup:
            from app.db.session import get_session_factory
            from app.seed_demo import seed_demo

            try:
                with get_session_factory()() as db:
                    created = seed_demo(db)
                logger.info(
                    "Demo seed %s",
                    "created demo data" if created else "skipped (data already present)",
                )
            except Exception:  # noqa: BLE001 - keep the API available for health/debugging
                logger.exception("Demo seed failed; demo endpoints will report unavailable")
        yield

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Evaluation and observability for RAG and LLM applications.",
        debug=settings.debug,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)

    app.state.auth_rate_limiter = RateLimiter(
        enabled=settings.rate_limit_enabled,
        limit=settings.rate_limit_auth_per_window,
        window_seconds=settings.rate_limit_window_seconds,
    )
    app.state.expensive_rate_limiter = RateLimiter(
        enabled=settings.rate_limit_enabled,
        limit=settings.rate_limit_expensive_per_window,
        window_seconds=settings.rate_limit_window_seconds,
    )

    @app.exception_handler(AppError)
    async def _handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    app.include_router(api_router, prefix="/api/v1")

    return app


app = create_app()
