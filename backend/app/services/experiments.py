"""Experiment creation and evaluation execution."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.evaluation.metrics import (
    ANSWER_RELEVANCY,
    ANSWER_RELEVANCY_HEURISTIC_VERSION,
    ANSWER_SIMILARITY,
    ANSWER_SIMILARITY_VERSION,
    CONTEXT_PRECISION,
    CONTEXT_PRECISION_VERSION,
    CONTEXT_RECALL,
    CONTEXT_RECALL_VERSION,
    FAITHFULNESS,
    FAITHFULNESS_HEURISTIC_VERSION,
    METRIC_NAMES,
    EvaluationInput,
    evaluate_all,
)
from app.jobs.queue import get_job_queue
from app.models import (
    EXPERIMENT_RESULT_STATUS_FAILED,
    EXPERIMENT_RESULT_STATUS_SUCCEEDED,
    EXPERIMENT_STATUS_FAILED,
    EXPERIMENT_STATUS_QUEUED,
    EXPERIMENT_STATUS_RUNNING,
    EXPERIMENT_STATUS_SUCCEEDED,
    TRACE_KIND_EXPERIMENT,
    TRACE_STATUS_SUCCEEDED,
    Dataset,
    DatasetExample,
    Experiment,
    ExperimentResult,
    Project,
    User,
    Workspace,
)
from app.providers import get_embedding_provider, get_llm_provider
from app.providers.base import EmbeddingProvider, LLMProvider
from app.services import traces
from app.services.errors import NotFoundError, ValidationError
from app.services.query import answer_query
from app.services.traces import TraceEventInput

RUN_EXPERIMENT_JOB = "run_experiment"
_CONFIG_SNAPSHOT_VERSION = 1
_TERMINAL_STATUSES = (EXPERIMENT_STATUS_SUCCEEDED, EXPERIMENT_STATUS_FAILED)


@dataclass(frozen=True)
class MetricDelta:
    name: str
    base_mean: float | None
    candidate_mean: float | None
    delta: float | None


@dataclass(frozen=True)
class ConfigDifference:
    path: str
    base: Any
    candidate: Any


@dataclass(frozen=True)
class ExampleComparison:
    key: str
    position: int
    question: str
    base_status: str | None
    candidate_status: str | None
    base_metrics: dict[str, float]
    candidate_metrics: dict[str, float]
    metric_deltas: dict[str, float | None]
    base_latency_ms: float | None
    candidate_latency_ms: float | None
    latency_delta_ms: float | None


@dataclass(frozen=True)
class ExperimentComparison:
    base_id: uuid.UUID
    candidate_id: uuid.UUID
    base_name: str | None
    candidate_name: str | None
    base_status: str
    candidate_status: str
    same_dataset: bool
    metric_deltas: list[MetricDelta]
    base_latency_ms: float | None
    candidate_latency_ms: float | None
    latency_delta_ms: float | None
    base_example_count: int
    candidate_example_count: int
    base_failed_count: int
    candidate_failed_count: int
    config_differences: list[ConfigDifference]
    examples: list[ExampleComparison]


_METRIC_VERSIONS = {
    CONTEXT_PRECISION: CONTEXT_PRECISION_VERSION,
    CONTEXT_RECALL: CONTEXT_RECALL_VERSION,
    ANSWER_SIMILARITY: ANSWER_SIMILARITY_VERSION,
    FAITHFULNESS: FAITHFULNESS_HEURISTIC_VERSION,
    ANSWER_RELEVANCY: ANSWER_RELEVANCY_HEURISTIC_VERSION,
}


def _owned_experiment(db: Session, owner: User, experiment_id: uuid.UUID) -> Experiment:
    experiment = db.scalar(
        select(Experiment)
        .join(Project, Experiment.project_id == Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Experiment.id == experiment_id, Workspace.owner_id == owner.id)
    )
    if experiment is None:
        raise NotFoundError("Experiment not found")
    return experiment


def _project_dataset(db: Session, *, project: Project, dataset_id: uuid.UUID) -> Dataset:
    dataset = db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.project_id == project.id)
    )
    if dataset is None:
        raise NotFoundError("Dataset not found")
    return dataset


def _example_count(db: Session, dataset_id: uuid.UUID) -> int:
    return len(
        db.scalars(select(DatasetExample.id).where(DatasetExample.dataset_id == dataset_id)).all()
    )


def _validate_metrics(metrics: list[str] | None) -> list[str]:
    if metrics is None:
        return list(METRIC_NAMES)
    selected = list(dict.fromkeys(metrics))
    if not selected:
        raise ValidationError("At least one evaluation metric must be selected")
    unknown = [metric for metric in selected if metric not in METRIC_NAMES]
    if unknown:
        raise ValidationError(f"Unknown evaluation metrics: {', '.join(sorted(unknown))}")
    return selected


def _build_config(
    *,
    settings: Settings,
    dataset: Dataset,
    example_count: int,
    top_k: int,
    metrics: list[str],
    enable_llm_judge: bool,
    embeddings: EmbeddingProvider,
    llm: LLMProvider,
) -> dict[str, Any]:
    return {
        "snapshot_version": _CONFIG_SNAPSHOT_VERSION,
        "dataset": {
            "id": str(dataset.id),
            "name": dataset.name,
            "description": dataset.description,
            "example_count": example_count,
        },
        "retrieval": {
            "top_k": top_k,
            "max_context_chars": settings.max_context_chars,
            "embedding_provider": settings.embedding_provider,
            "embedding_model": embeddings.model,
            "embedding_dimension": embeddings.dimension,
        },
        "llm": {
            "provider": llm.name,
            "model": llm.model,
            "temperature": settings.llm_temperature,
        },
        "evaluation": {
            "metrics": metrics,
            "enable_llm_judge": enable_llm_judge,
            "metric_versions": {metric: _METRIC_VERSIONS[metric] for metric in metrics},
        },
    }


def create_experiment(
    db: Session,
    *,
    project: Project,
    dataset_id: uuid.UUID,
    name: str | None = None,
    retrieval_top_k: int | None = None,
    metrics: list[str] | None = None,
    enable_llm_judge: bool | None = None,
) -> Experiment:
    settings = get_settings()
    dataset = _project_dataset(db, project=project, dataset_id=dataset_id)
    example_count = _example_count(db, dataset.id)
    if example_count == 0:
        raise ValidationError("Dataset has no examples to evaluate")

    selected_metrics = _validate_metrics(metrics)
    embeddings = get_embedding_provider()
    llm = get_llm_provider()

    judge_available = settings.enable_llm_judge and llm.name != "mock"
    if enable_llm_judge is True and not judge_available:
        raise ValidationError(
            "LLM judge is not available; enable it server-side and use a non-mock provider"
        )
    judge_enabled = judge_available if enable_llm_judge is None else enable_llm_judge

    cleaned_name = name.strip() if name else None
    if cleaned_name == "":
        cleaned_name = None

    config = _build_config(
        settings=settings,
        dataset=dataset,
        example_count=example_count,
        top_k=retrieval_top_k or settings.retrieval_top_k,
        metrics=selected_metrics,
        enable_llm_judge=judge_enabled,
        embeddings=embeddings,
        llm=llm,
    )
    experiment = Experiment(
        project_id=project.id,
        dataset_id=dataset.id,
        name=cleaned_name,
        status=EXPERIMENT_STATUS_QUEUED,
        config=config,
        example_count=example_count,
    )
    db.add(experiment)
    db.flush()

    job = get_job_queue(db).enqueue(
        job_type=RUN_EXPERIMENT_JOB,
        payload={"experiment_id": str(experiment.id)},
        idempotency_key=f"experiment:{experiment.id}",
        max_attempts=settings.job_max_attempts,
    )
    experiment.job_id = job.id
    db.commit()
    db.refresh(experiment)
    return experiment


def list_experiments(db: Session, *, project: Project) -> list[Experiment]:
    return list(
        db.scalars(
            select(Experiment)
            .where(Experiment.project_id == project.id)
            .order_by(Experiment.created_at.desc(), Experiment.id.desc())
        )
    )


def get_experiment(db: Session, *, owner: User, experiment_id: uuid.UUID) -> Experiment:
    return _owned_experiment(db, owner, experiment_id)


def list_results(db: Session, *, owner: User, experiment_id: uuid.UUID) -> list[ExperimentResult]:
    experiment = _owned_experiment(db, owner, experiment_id)
    return list(
        db.scalars(
            select(ExperimentResult)
            .where(ExperimentResult.experiment_id == experiment.id)
            .order_by(ExperimentResult.position)
        )
    )


def _safe_error(exc: Exception) -> str:
    message = str(exc).strip() or type(exc).__name__
    return f"{type(exc).__name__}: {message}"[:2000]


def _aggregate_metrics(results: list[ExperimentResult], metrics: list[str]) -> dict[str, Any]:
    aggregate: dict[str, Any] = {"metrics": {}}
    for metric in metrics:
        scores = [
            float(result.metrics[metric]["score"])
            for result in results
            if result.status == EXPERIMENT_RESULT_STATUS_SUCCEEDED
            and metric in result.metrics
            and isinstance(result.metrics[metric], dict)
            and "score" in result.metrics[metric]
        ]
        if scores:
            aggregate["metrics"][metric] = {
                "mean": round(sum(scores) / len(scores), 6),
                "min": round(min(scores), 6),
                "max": round(max(scores), 6),
                "count": len(scores),
            }
    return aggregate


def _result_metrics(report: Any, selected: list[str]) -> dict[str, Any]:
    return {name: asdict(report.metrics[name]) for name in selected if name in report.metrics}


def run_experiment(
    db: Session,
    *,
    experiment_id: uuid.UUID,
    embeddings: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
) -> None:
    """Execute an experiment. Safe to call more than once for the same id."""
    experiment = db.get(Experiment, experiment_id)
    if experiment is None or experiment.status == EXPERIMENT_STATUS_SUCCEEDED:
        return

    settings = get_settings()
    embeddings = embeddings or get_embedding_provider()
    llm = llm or get_llm_provider()

    config = experiment.config or {}
    retrieval = config.get("retrieval", {})
    evaluation = config.get("evaluation", {})
    top_k = int(retrieval.get("top_k", settings.retrieval_top_k))
    max_context_chars = int(retrieval.get("max_context_chars", settings.max_context_chars))
    selected_metrics = [
        metric for metric in evaluation.get("metrics", list(METRIC_NAMES)) if metric in METRIC_NAMES
    ] or list(METRIC_NAMES)
    enable_judge = bool(evaluation.get("enable_llm_judge", False))

    owner_row = db.execute(
        select(Project, User)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .join(User, Workspace.owner_id == User.id)
        .where(Project.id == experiment.project_id)
    ).one_or_none()
    if owner_row is None:
        raise NotFoundError("Experiment project not found")
    project, owner = owner_row

    examples = list(
        db.scalars(
            select(DatasetExample)
            .where(DatasetExample.dataset_id == experiment.dataset_id)
            .order_by(DatasetExample.created_at, DatasetExample.id)
        )
    )

    now = datetime.now(UTC)
    experiment.status = EXPERIMENT_STATUS_RUNNING
    experiment.started_at = now
    experiment.finished_at = None
    experiment.error = None
    experiment.aggregate_metrics = None
    experiment.example_count = len(examples)
    experiment.succeeded_count = 0
    experiment.failed_count = 0
    db.execute(delete(ExperimentResult).where(ExperimentResult.experiment_id == experiment.id))
    db.commit()

    if not examples:
        experiment.status = EXPERIMENT_STATUS_FAILED
        experiment.error = "Dataset has no examples to evaluate"
        experiment.finished_at = datetime.now(UTC)
        db.commit()
        return

    for position, example in enumerate(examples):
        answer = None
        error_text = None
        try:
            answer = answer_query(
                db,
                owner=owner,
                project=project,
                question=example.question,
                top_k=top_k,
                embedding_provider=embeddings,
                llm_provider=llm,
                max_context_chars=max_context_chars,
            )
            report = evaluate_all(
                EvaluationInput(
                    question=example.question,
                    expected_answer=example.expected_answer,
                    generated_answer=answer.answer,
                    retrieved_contexts=[chunk.content for chunk in answer.chunks],
                    reference_context=example.reference_context,
                ),
                embeddings=embeddings,
                llm=llm,
                enable_judge=enable_judge,
            )
            result = ExperimentResult(
                experiment_id=experiment.id,
                dataset_example_id=example.id,
                position=position,
                status=EXPERIMENT_RESULT_STATUS_SUCCEEDED,
                question=example.question,
                expected_answer=example.expected_answer,
                reference_context=example.reference_context,
                example_metadata=dict(example.example_metadata or {}),
                answer=answer.answer,
                provider=answer.provider,
                model=answer.model,
                usage=answer.usage,
                retrieval_ms=answer.retrieval_ms,
                generation_ms=answer.generation_ms,
                latency_ms=answer.latency_ms,
                retrieved_chunks=[
                    {
                        "chunk_id": str(chunk.chunk_id),
                        "document_id": str(chunk.document_id),
                        "filename": chunk.filename,
                        "chunk_index": chunk.chunk_index,
                        "content": chunk.content,
                        "score": round(chunk.score, 6),
                    }
                    for chunk in answer.chunks
                ],
                metrics=_result_metrics(report, selected_metrics),
            )
        except Exception as exc:  # noqa: BLE001 - per-example failures are persisted
            error_text = _safe_error(exc)
            result = ExperimentResult(
                experiment_id=experiment.id,
                dataset_example_id=example.id,
                position=position,
                status=EXPERIMENT_RESULT_STATUS_FAILED,
                question=example.question,
                expected_answer=example.expected_answer,
                reference_context=example.reference_context,
                example_metadata=dict(example.example_metadata or {}),
                retrieved_chunks=[],
                metrics={},
                error=error_text,
            )
        db.add(result)
        db.commit()

        if answer is None:
            traces.record_failed_trace(
                db,
                project=project,
                kind=TRACE_KIND_EXPERIMENT,
                question=example.question,
                error=error_text or "Unknown error",
                experiment_id=experiment.id,
                experiment_result_id=result.id,
            )
        else:
            traces.record_trace(
                db,
                project=project,
                kind=TRACE_KIND_EXPERIMENT,
                status=TRACE_STATUS_SUCCEEDED,
                question=example.question,
                answer=answer.answer,
                provider=answer.provider,
                model=answer.model,
                usage=answer.usage,
                retrieval_ms=answer.retrieval_ms,
                generation_ms=answer.generation_ms,
                latency_ms=answer.latency_ms,
                chunks=traces.chunk_payload(answer.chunks),
                experiment_id=experiment.id,
                experiment_result_id=result.id,
                events=[
                    TraceEventInput(
                        name="retrieval",
                        status=TRACE_STATUS_SUCCEEDED,
                        duration_ms=answer.retrieval_ms,
                        detail={"chunk_count": len(answer.chunks)},
                    ),
                    TraceEventInput(
                        name="generation",
                        status=TRACE_STATUS_SUCCEEDED,
                        duration_ms=answer.generation_ms,
                        detail={"provider": answer.provider, "model": answer.model},
                    ),
                ],
            )

    results = list(
        db.scalars(
            select(ExperimentResult)
            .where(ExperimentResult.experiment_id == experiment.id)
            .order_by(ExperimentResult.position)
        )
    )
    succeeded = sum(1 for result in results if result.status == EXPERIMENT_RESULT_STATUS_SUCCEEDED)
    failed = len(results) - succeeded
    finished = datetime.now(UTC)
    experiment.succeeded_count = succeeded
    experiment.failed_count = failed
    experiment.example_count = len(results)
    experiment.aggregate_metrics = _aggregate_metrics(results, selected_metrics)
    experiment.finished_at = finished
    if started := experiment.started_at:
        experiment.aggregate_metrics["duration_ms"] = round(
            (finished - started).total_seconds() * 1000, 2
        )
    if failed:
        experiment.status = EXPERIMENT_STATUS_FAILED
        experiment.error = f"{failed} of {len(results)} examples failed"
    else:
        experiment.status = EXPERIMENT_STATUS_SUCCEEDED
    db.commit()
