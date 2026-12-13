"""SQLAlchemy models.

Importing this package registers all models on ``Base.metadata`` so that
Alembic autogeneration and ``create_all`` can discover them.
"""

from app.models.datasets import Dataset, DatasetExample
from app.models.documents import (
    DOCUMENT_STATUS_FAILED,
    DOCUMENT_STATUS_INDEXED,
    DOCUMENT_STATUS_PENDING,
    DOCUMENT_STATUS_PROCESSING,
    Document,
    DocumentChunk,
)
from app.models.experiments import (
    EXPERIMENT_RESULT_STATUS_FAILED,
    EXPERIMENT_RESULT_STATUS_SUCCEEDED,
    EXPERIMENT_STATUS_FAILED,
    EXPERIMENT_STATUS_QUEUED,
    EXPERIMENT_STATUS_RUNNING,
    EXPERIMENT_STATUS_SUCCEEDED,
    Experiment,
    ExperimentResult,
)
from app.models.identity import Project, User, Workspace
from app.models.jobs import (
    JOB_STATUS_FAILED,
    JOB_STATUS_QUEUED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    Job,
)
from app.models.traces import (
    TRACE_KIND_EXPERIMENT,
    TRACE_KIND_QUERY,
    TRACE_STATUS_FAILED,
    TRACE_STATUS_SUCCEEDED,
    Trace,
    TraceEvent,
)

__all__ = [
    "DOCUMENT_STATUS_FAILED",
    "DOCUMENT_STATUS_INDEXED",
    "DOCUMENT_STATUS_PENDING",
    "DOCUMENT_STATUS_PROCESSING",
    "EXPERIMENT_RESULT_STATUS_FAILED",
    "EXPERIMENT_RESULT_STATUS_SUCCEEDED",
    "EXPERIMENT_STATUS_FAILED",
    "EXPERIMENT_STATUS_QUEUED",
    "EXPERIMENT_STATUS_RUNNING",
    "EXPERIMENT_STATUS_SUCCEEDED",
    "JOB_STATUS_FAILED",
    "JOB_STATUS_QUEUED",
    "JOB_STATUS_RUNNING",
    "JOB_STATUS_SUCCEEDED",
    "TRACE_KIND_EXPERIMENT",
    "TRACE_KIND_QUERY",
    "TRACE_STATUS_FAILED",
    "TRACE_STATUS_SUCCEEDED",
    "Document",
    "DocumentChunk",
    "Dataset",
    "DatasetExample",
    "Experiment",
    "ExperimentResult",
    "Job",
    "Project",
    "Trace",
    "TraceEvent",
    "User",
    "Workspace",
]
