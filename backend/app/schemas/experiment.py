"""Experiment request and response schemas."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ExperimentCreate(BaseModel):
    dataset_id: uuid.UUID
    name: str | None = Field(default=None, max_length=120)
    retrieval_top_k: int | None = Field(default=None, ge=1, le=20)
    metrics: list[str] | None = None
    enable_llm_judge: bool | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if not name:
            raise ValueError("Experiment name must not be blank")
        return name

    @field_validator("metrics")
    @classmethod
    def metrics_must_not_be_empty(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and not value:
            raise ValueError("At least one evaluation metric must be selected")
        return value


class ExperimentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    dataset_id: uuid.UUID
    job_id: uuid.UUID | None
    name: str | None
    status: str
    config: dict[str, Any]
    aggregate_metrics: dict[str, Any] | None
    example_count: int
    succeeded_count: int
    failed_count: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ExperimentResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    experiment_id: uuid.UUID
    dataset_example_id: uuid.UUID | None
    position: int
    status: str
    question: str
    expected_answer: str
    reference_context: str | None
    metadata: dict[str, Any] = Field(validation_alias="example_metadata")
    answer: str | None
    provider: str | None
    model: str | None
    usage: dict[str, int] | None
    retrieval_ms: float | None
    generation_ms: float | None
    latency_ms: float | None
    retrieved_chunks: list[dict[str, Any]]
    metrics: dict[str, Any]
    error: str | None
    created_at: datetime
    updated_at: datetime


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
class ComparisonResultView:
    id: uuid.UUID
    position: int
    status: str
    question: str
    answer: str | None
    metrics: dict[str, Any]
    error: str | None


@dataclass(frozen=True)
class ExampleComparisonView:
    key: str
    question: str
    reference_context: str | None
    base_result: ComparisonResultView | None
    candidate_result: ComparisonResultView | None
    base_metrics: dict[str, float]
    candidate_metrics: dict[str, float]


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
    examples: list[ExampleComparisonView]
