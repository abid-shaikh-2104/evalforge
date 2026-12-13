"""Experiment creation, inspection, comparison, and results endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession, ExpensiveRateLimit
from app.models import ExperimentResult
from app.schemas.experiment import (
    ComparisonResultView,
    ConfigDifference,
    ExampleComparisonView,
    ExperimentComparison,
    ExperimentCreate,
    ExperimentRead,
    ExperimentResultRead,
    MetricDelta,
)
from app.services import experiments, identity

router = APIRouter(tags=["experiments"])


@router.post(
    "/projects/{project_id}/experiments",
    response_model=ExperimentRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_experiment(
    project_id: uuid.UUID,
    payload: ExperimentCreate,
    db: DbSession,
    current_user: CurrentUser,
    _rate: ExpensiveRateLimit,
) -> ExperimentRead:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    experiment = experiments.create_experiment(
        db,
        project=project,
        dataset_id=payload.dataset_id,
        name=payload.name,
        retrieval_top_k=payload.retrieval_top_k,
        metrics=payload.metrics,
        enable_llm_judge=payload.enable_llm_judge,
    )
    return ExperimentRead.model_validate(experiment)


@router.get("/projects/{project_id}/experiments", response_model=list[ExperimentRead])
def list_experiments(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[ExperimentRead]:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    return [
        ExperimentRead.model_validate(experiment)
        for experiment in experiments.list_experiments(db, project=project)
    ]


def _metric_delta(base: float | None, candidate: float | None) -> float | None:
    if base is None or candidate is None:
        return None
    return round(candidate - base, 6)


def _compare_metrics(
    base_results: list[ExperimentResult],
    candidate_results: list[ExperimentResult],
    metrics: list[str],
) -> list[MetricDelta]:
    from app.services.experiments import _aggregate_metrics

    base_agg = _aggregate_metrics(base_results, metrics)
    candidate_agg = _aggregate_metrics(candidate_results, metrics)

    deltas: list[MetricDelta] = []
    for metric in metrics:
        base_mean = base_agg["metrics"].get(metric, {}).get("mean")
        candidate_mean = candidate_agg["metrics"].get(metric, {}).get("mean")
        deltas.append(
            MetricDelta(
                name=metric,
                base_mean=base_mean,
                candidate_mean=candidate_mean,
                delta=_metric_delta(base_mean, candidate_mean),
            )
        )
    return deltas


def _config_differences(
    base_config: dict[str, Any], candidate_config: dict[str, Any], path: str = ""
) -> list[ConfigDifference]:
    differences: list[ConfigDifference] = []

    all_keys = set(base_config.keys()) | set(candidate_config.keys())
    for key in sorted(all_keys):
        new_path = f"{path}.{key}" if path else key
        base_val = base_config.get(key)
        candidate_val = candidate_config.get(key)

        if isinstance(base_val, dict) and isinstance(candidate_val, dict):
            differences.extend(_config_differences(base_val, candidate_val, new_path))
        elif base_val != candidate_val:
            differences.append(
                ConfigDifference(path=new_path, base=base_val, candidate=candidate_val)
            )

    return differences


def _result_view(result: ExperimentResult | None) -> ComparisonResultView | None:
    if result is None:
        return None
    return ComparisonResultView(
        id=result.id,
        position=result.position,
        status=result.status,
        question=result.question,
        answer=result.answer,
        metrics=result.metrics or {},
        error=result.error,
    )


# Registered before ``/experiments/{experiment_id}`` so the literal "compare"
# path is not captured as an experiment id.
@router.get(
    "/experiments/compare",
    response_model=ExperimentComparison,
    status_code=status.HTTP_200_OK,
)
def compare_experiments(
    base_experiment_id: uuid.UUID,
    candidate_experiment_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ExperimentComparison:
    base_experiment = experiments._owned_experiment(db, current_user, base_experiment_id)
    candidate_experiment = experiments._owned_experiment(db, current_user, candidate_experiment_id)

    base_results = experiments.list_results(
        db, owner=current_user, experiment_id=base_experiment.id
    )
    candidate_results = experiments.list_results(
        db, owner=current_user, experiment_id=candidate_experiment.id
    )

    base_config = base_experiment.config or {}
    candidate_config = candidate_experiment.config or {}
    base_metrics_config = list((base_config.get("evaluation") or {}).get("metrics") or [])
    candidate_metrics_config = list((candidate_config.get("evaluation") or {}).get("metrics") or [])
    selected_metrics = base_metrics_config + [
        metric for metric in candidate_metrics_config if metric not in base_metrics_config
    ]
    metric_deltas = _compare_metrics(base_results, candidate_results, selected_metrics)

    config_diffs = _config_differences(base_config, candidate_config)

    same_dataset = base_experiment.dataset_id == candidate_experiment.dataset_id

    base_result_map = {result.position: result for result in base_results}
    candidate_result_map = {result.position: result for result in candidate_results}
    all_positions = sorted(set(base_result_map) | set(candidate_result_map))

    examples: list[ExampleComparisonView] = []
    for position in all_positions:
        base_result = base_result_map.get(position)
        candidate_result = candidate_result_map.get(position)

        base_metrics = {
            metric: float(base_result.metrics[metric].get("score", 0))
            for metric in selected_metrics
            if base_result is not None and isinstance((base_result.metrics or {}).get(metric), dict)
        }
        candidate_metrics = {
            metric: float(candidate_result.metrics[metric].get("score", 0))
            for metric in selected_metrics
            if candidate_result is not None
            and isinstance((candidate_result.metrics or {}).get(metric), dict)
        }

        source = base_result or candidate_result
        examples.append(
            ExampleComparisonView(
                key=f"position-{position}",
                question=source.question if source else "",
                reference_context=source.reference_context if source else None,
                base_result=_result_view(base_result),
                candidate_result=_result_view(candidate_result),
                base_metrics=base_metrics,
                candidate_metrics=candidate_metrics,
            )
        )

    return ExperimentComparison(
        base_id=base_experiment.id,
        candidate_id=candidate_experiment.id,
        base_name=base_experiment.name,
        candidate_name=candidate_experiment.name,
        base_status=base_experiment.status,
        candidate_status=candidate_experiment.status,
        same_dataset=same_dataset,
        metric_deltas=metric_deltas,
        base_latency_ms=base_experiment.aggregate_metrics.get("duration_ms")
        if base_experiment.aggregate_metrics
        else None,
        candidate_latency_ms=candidate_experiment.aggregate_metrics.get("duration_ms")
        if candidate_experiment.aggregate_metrics
        else None,
        latency_delta_ms=_metric_delta(
            base_experiment.aggregate_metrics.get("duration_ms")
            if base_experiment.aggregate_metrics
            else None,
            candidate_experiment.aggregate_metrics.get("duration_ms")
            if candidate_experiment.aggregate_metrics
            else None,
        ),
        base_example_count=base_experiment.example_count,
        candidate_example_count=candidate_experiment.example_count,
        base_failed_count=base_experiment.failed_count,
        candidate_failed_count=candidate_experiment.failed_count,
        config_differences=config_diffs,
        examples=examples,
    )


@router.get("/experiments/{experiment_id}", response_model=ExperimentRead)
def get_experiment(
    experiment_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> ExperimentRead:
    experiment = experiments.get_experiment(db, owner=current_user, experiment_id=experiment_id)
    return ExperimentRead.model_validate(experiment)


@router.get(
    "/experiments/{experiment_id}/results",
    response_model=list[ExperimentResultRead],
)
def list_experiment_results(
    experiment_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[ExperimentResultRead]:
    results = experiments.list_results(db, owner=current_user, experiment_id=experiment_id)
    return [ExperimentResultRead.model_validate(result) for result in results]
