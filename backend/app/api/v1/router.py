"""Aggregate router for API v1."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    dashboard,
    datasets,
    demo,
    documents,
    experiments,
    health,
    projects,
    query,
    traces,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(demo.router)
api_router.include_router(workspaces.router)
api_router.include_router(projects.router)
api_router.include_router(documents.router)
api_router.include_router(datasets.router)
api_router.include_router(query.router)
api_router.include_router(experiments.router)
api_router.include_router(traces.router)
api_router.include_router(dashboard.router)
