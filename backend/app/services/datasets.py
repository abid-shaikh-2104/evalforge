"""Dataset CRUD, example management, and CSV import."""

from __future__ import annotations

import csv
import io
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Dataset, DatasetExample, Experiment, Project, User, Workspace
from app.services.errors import ConflictError, NotFoundError, PayloadTooLargeError, ValidationError

MAX_QUESTION_CHARS = 4000
MAX_EXPECTED_ANSWER_CHARS = 10000
MAX_REFERENCE_CONTEXT_CHARS = 20000
_MAX_REPORTED_INVALID_ROWS = 100

_REQUIRED_COLUMNS = ("question", "expected_answer")


@dataclass(frozen=True)
class DatasetSummary:
    dataset: Dataset
    example_count: int


@dataclass(frozen=True)
class ImportRowError:
    row: int
    error: str


@dataclass(frozen=True)
class ImportResult:
    total_rows: int
    imported: int
    skipped_duplicates: int
    invalid_row_count: int
    invalid_rows: list[ImportRowError] = field(default_factory=list)


def _owned_dataset(db: Session, owner: User, dataset_id: uuid.UUID) -> Dataset:
    dataset = db.scalar(
        select(Dataset)
        .join(Project, Dataset.project_id == Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Dataset.id == dataset_id, Workspace.owner_id == owner.id)
    )
    if dataset is None:
        raise NotFoundError("Dataset not found")
    return dataset


def _owned_example(db: Session, owner: User, example_id: uuid.UUID) -> DatasetExample:
    example = db.scalar(
        select(DatasetExample)
        .join(Dataset, DatasetExample.dataset_id == Dataset.id)
        .join(Project, Dataset.project_id == Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(DatasetExample.id == example_id, Workspace.owner_id == owner.id)
    )
    if example is None:
        raise NotFoundError("Dataset example not found")
    return example


def _count_examples(db: Session, dataset_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(DatasetExample)
            .where(DatasetExample.dataset_id == dataset_id)
        )
        or 0
    )


def _summary(db: Session, dataset: Dataset) -> DatasetSummary:
    return DatasetSummary(dataset=dataset, example_count=_count_examples(db, dataset.id))


def _name_taken(
    db: Session, *, project_id: uuid.UUID, name: str, exclude_id: uuid.UUID | None = None
) -> bool:
    query = select(Dataset.id).where(
        Dataset.project_id == project_id,
        func.lower(Dataset.name) == name.lower(),
    )
    if exclude_id is not None:
        query = query.where(Dataset.id != exclude_id)
    return db.scalar(query) is not None


def list_datasets(db: Session, *, project: Project) -> list[DatasetSummary]:
    datasets = db.scalars(
        select(Dataset).where(Dataset.project_id == project.id).order_by(Dataset.created_at.desc())
    )
    return [_summary(db, dataset) for dataset in datasets]


def create_dataset(
    db: Session, *, project: Project, name: str, description: str | None = None
) -> DatasetSummary:
    cleaned = name.strip()
    if not cleaned:
        raise ValidationError("Dataset name must not be blank")
    if _name_taken(db, project_id=project.id, name=cleaned):
        raise ConflictError("A dataset with that name already exists in this project")
    dataset = Dataset(project_id=project.id, name=cleaned, description=description)
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return _summary(db, dataset)


def get_dataset(db: Session, *, owner: User, dataset_id: uuid.UUID) -> DatasetSummary:
    return _summary(db, _owned_dataset(db, owner, dataset_id))


def update_dataset(
    db: Session,
    *,
    owner: User,
    dataset_id: uuid.UUID,
    name: str | None = None,
    description: str | None = None,
) -> DatasetSummary:
    dataset = _owned_dataset(db, owner, dataset_id)
    if name is not None:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Dataset name must not be blank")
        if _name_taken(db, project_id=dataset.project_id, name=cleaned, exclude_id=dataset.id):
            raise ConflictError("A dataset with that name already exists in this project")
        dataset.name = cleaned
    if description is not None:
        dataset.description = description
    db.commit()
    db.refresh(dataset)
    return _summary(db, dataset)


def delete_dataset(db: Session, *, owner: User, dataset_id: uuid.UUID) -> None:
    dataset = _owned_dataset(db, owner, dataset_id)
    experiment_count = (
        db.scalar(
            select(func.count()).select_from(Experiment).where(Experiment.dataset_id == dataset.id)
        )
        or 0
    )
    if experiment_count:
        raise ConflictError("Dataset has experiments and cannot be deleted; delete them first")
    db.delete(dataset)
    db.commit()


def list_examples(db: Session, *, owner: User, dataset_id: uuid.UUID) -> list[DatasetExample]:
    dataset = _owned_dataset(db, owner, dataset_id)
    return list(
        db.scalars(
            select(DatasetExample)
            .where(DatasetExample.dataset_id == dataset.id)
            .order_by(DatasetExample.created_at, DatasetExample.id)
        )
    )


def _validate_example(
    *,
    question: str,
    expected_answer: str,
    reference_context: str | None,
) -> None:
    if not question.strip():
        raise ValidationError("Question must not be blank")
    if not expected_answer.strip():
        raise ValidationError("Expected answer must not be blank")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValidationError(f"Question exceeds {MAX_QUESTION_CHARS} characters")
    if len(expected_answer) > MAX_EXPECTED_ANSWER_CHARS:
        raise ValidationError(f"Expected answer exceeds {MAX_EXPECTED_ANSWER_CHARS} characters")
    if reference_context is not None and len(reference_context) > MAX_REFERENCE_CONTEXT_CHARS:
        raise ValidationError(f"Reference context exceeds {MAX_REFERENCE_CONTEXT_CHARS} characters")


def create_example(
    db: Session,
    *,
    owner: User,
    dataset_id: uuid.UUID,
    question: str,
    expected_answer: str,
    reference_context: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> DatasetExample:
    dataset = _owned_dataset(db, owner, dataset_id)
    _validate_example(
        question=question, expected_answer=expected_answer, reference_context=reference_context
    )
    example = DatasetExample(
        dataset_id=dataset.id,
        question=question.strip(),
        expected_answer=expected_answer.strip(),
        reference_context=reference_context.strip() if reference_context else None,
        example_metadata=metadata or {},
    )
    db.add(example)
    db.commit()
    db.refresh(example)
    return example


def update_example(
    db: Session,
    *,
    owner: User,
    example_id: uuid.UUID,
    question: str | None = None,
    expected_answer: str | None = None,
    reference_context: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> DatasetExample:
    example = _owned_example(db, owner, example_id)
    next_question = example.question if question is None else question
    next_expected = example.expected_answer if expected_answer is None else expected_answer
    next_reference = example.reference_context if reference_context is None else reference_context
    _validate_example(
        question=next_question,
        expected_answer=next_expected,
        reference_context=next_reference,
    )
    if question is not None:
        example.question = question.strip()
    if expected_answer is not None:
        example.expected_answer = expected_answer.strip()
    if reference_context is not None:
        example.reference_context = reference_context.strip() or None
    if metadata is not None:
        example.example_metadata = metadata
    db.commit()
    db.refresh(example)
    return example


def delete_example(db: Session, *, owner: User, example_id: uuid.UUID) -> None:
    example = _owned_example(db, owner, example_id)
    db.delete(example)
    db.commit()


def _normalise_question(value: str) -> str:
    return " ".join(value.split()).casefold()


def _decode_csv(filename: str, data: bytes) -> str:
    if Path(filename).suffix.lower() != ".csv":
        raise ValidationError("Only CSV files are supported")
    if not data:
        raise ValidationError("CSV file is empty")
    if len(data) > get_settings().max_dataset_import_bytes:
        raise PayloadTooLargeError(
            f"CSV exceeds the {get_settings().max_dataset_import_bytes} byte import limit"
        )
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV files must be UTF-8 encoded") from exc


def import_examples_csv(
    db: Session, *, owner: User, dataset_id: uuid.UUID, filename: str, data: bytes
) -> ImportResult:
    dataset = _owned_dataset(db, owner, dataset_id)
    text = _decode_csv(filename, data)
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValidationError("CSV file has no header row")

    original_headers = [header for header in reader.fieldnames]
    normalised_headers = [header.strip().lower() for header in original_headers]
    if len(set(normalised_headers)) != len(normalised_headers):
        raise ValidationError("CSV header contains duplicate column names")

    header_map = {
        original: normalised
        for original, normalised in zip(original_headers, normalised_headers, strict=True)
    }
    missing = [column for column in _REQUIRED_COLUMNS if column not in normalised_headers]
    if missing:
        raise ValidationError(f"CSV is missing required columns: {', '.join(missing)}")

    existing_questions = {
        _normalise_question(question)
        for question in db.scalars(
            select(DatasetExample.question).where(DatasetExample.dataset_id == dataset.id)
        )
    }
    seen_questions: set[str] = set()
    pending: list[DatasetExample] = []
    invalid_rows: list[ImportRowError] = []
    invalid_row_count = 0
    skipped_duplicates = 0
    total_rows = 0
    max_rows = get_settings().max_dataset_import_rows

    for raw_row in reader:
        total_rows += 1
        if total_rows > max_rows:
            raise ValidationError(f"CSV exceeds the {max_rows} row import limit")
        row_number = reader.line_num

        if None in raw_row:
            invalid_row_count += 1
            if len(invalid_rows) < _MAX_REPORTED_INVALID_ROWS:
                invalid_rows.append(ImportRowError(row=row_number, error="Row has too many fields"))
            continue

        row = {
            header_map[key]: (value or "") for key, value in raw_row.items() if key in header_map
        }
        question = row.get("question", "").strip()
        expected_answer = row.get("expected_answer", "").strip()
        reference_context = row.get("reference_context", "").strip()
        metadata_raw = row.get("metadata", "").strip()

        error: str | None = None
        if not question:
            error = "question is required"
        elif len(question) > MAX_QUESTION_CHARS:
            error = f"question exceeds {MAX_QUESTION_CHARS} characters"
        elif not expected_answer:
            error = "expected_answer is required"
        elif len(expected_answer) > MAX_EXPECTED_ANSWER_CHARS:
            error = f"expected_answer exceeds {MAX_EXPECTED_ANSWER_CHARS} characters"
        elif reference_context and len(reference_context) > MAX_REFERENCE_CONTEXT_CHARS:
            error = f"reference_context exceeds {MAX_REFERENCE_CONTEXT_CHARS} characters"

        metadata: dict[str, Any] = {}
        if error is None and metadata_raw:
            try:
                parsed = json.loads(metadata_raw)
            except json.JSONDecodeError:
                error = "metadata must be valid JSON"
            else:
                if not isinstance(parsed, dict):
                    error = "metadata must be a JSON object"
                else:
                    metadata = parsed

        if error is not None:
            invalid_row_count += 1
            if len(invalid_rows) < _MAX_REPORTED_INVALID_ROWS:
                invalid_rows.append(ImportRowError(row=row_number, error=error))
            continue

        key = _normalise_question(question)
        if key in existing_questions or key in seen_questions:
            skipped_duplicates += 1
            continue
        seen_questions.add(key)
        pending.append(
            DatasetExample(
                dataset_id=dataset.id,
                question=question,
                expected_answer=expected_answer,
                reference_context=reference_context or None,
                example_metadata=metadata,
            )
        )

    if pending:
        db.add_all(pending)
        db.commit()

    return ImportResult(
        total_rows=total_rows,
        imported=len(pending),
        skipped_duplicates=skipped_duplicates,
        invalid_row_count=invalid_row_count,
        invalid_rows=invalid_rows,
    )
