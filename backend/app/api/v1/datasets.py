"""Dataset and dataset example endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile, status

from app.api.deps import CurrentUser, DbSession, ExpensiveRateLimit
from app.core.config import get_settings
from app.schemas.dataset import (
    DatasetCreate,
    DatasetRead,
    DatasetUpdate,
    ExampleCreate,
    ExampleRead,
    ExampleUpdate,
    ImportResultRead,
    ImportRowErrorRead,
)
from app.services import datasets, identity

router = APIRouter(tags=["datasets"])


def _dataset_read(summary: datasets.DatasetSummary) -> DatasetRead:
    dataset = summary.dataset
    return DatasetRead(
        id=dataset.id,
        project_id=dataset.project_id,
        name=dataset.name,
        description=dataset.description,
        example_count=summary.example_count,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )


@router.post(
    "/projects/{project_id}/datasets",
    response_model=DatasetRead,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset(
    project_id: uuid.UUID,
    payload: DatasetCreate,
    db: DbSession,
    current_user: CurrentUser,
) -> DatasetRead:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    summary = datasets.create_dataset(
        db, project=project, name=payload.name, description=payload.description
    )
    return _dataset_read(summary)


@router.get("/projects/{project_id}/datasets", response_model=list[DatasetRead])
def list_datasets(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[DatasetRead]:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    return [_dataset_read(summary) for summary in datasets.list_datasets(db, project=project)]


@router.get("/datasets/{dataset_id}", response_model=DatasetRead)
def get_dataset(
    dataset_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> DatasetRead:
    return _dataset_read(datasets.get_dataset(db, owner=current_user, dataset_id=dataset_id))


@router.patch("/datasets/{dataset_id}", response_model=DatasetRead)
def update_dataset(
    dataset_id: uuid.UUID,
    payload: DatasetUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> DatasetRead:
    summary = datasets.update_dataset(
        db,
        owner=current_user,
        dataset_id=dataset_id,
        name=payload.name,
        description=payload.description,
    )
    return _dataset_read(summary)


@router.delete("/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(
    dataset_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> Response:
    datasets.delete_dataset(db, owner=current_user, dataset_id=dataset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/datasets/{dataset_id}/examples", response_model=list[ExampleRead])
def list_examples(
    dataset_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> list[ExampleRead]:
    examples = datasets.list_examples(db, owner=current_user, dataset_id=dataset_id)
    return [ExampleRead.model_validate(example) for example in examples]


@router.post(
    "/datasets/{dataset_id}/examples",
    response_model=ExampleRead,
    status_code=status.HTTP_201_CREATED,
)
def create_example(
    dataset_id: uuid.UUID,
    payload: ExampleCreate,
    db: DbSession,
    current_user: CurrentUser,
) -> ExampleRead:
    example = datasets.create_example(
        db,
        owner=current_user,
        dataset_id=dataset_id,
        question=payload.question,
        expected_answer=payload.expected_answer,
        reference_context=payload.reference_context,
        metadata=payload.metadata,
    )
    return ExampleRead.model_validate(example)


@router.post("/datasets/{dataset_id}/import", response_model=ImportResultRead)
def import_examples(
    dataset_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    db: DbSession,
    current_user: CurrentUser,
    _rate: ExpensiveRateLimit,
) -> ImportResultRead:
    limit = get_settings().max_dataset_import_bytes
    data = file.file.read(limit + 1)
    result = datasets.import_examples_csv(
        db,
        owner=current_user,
        dataset_id=dataset_id,
        filename=file.filename or "upload.csv",
        data=data,
    )
    return ImportResultRead(
        total_rows=result.total_rows,
        imported=result.imported,
        skipped_duplicates=result.skipped_duplicates,
        invalid_row_count=result.invalid_row_count,
        invalid_rows=[
            ImportRowErrorRead(row=row.row, error=row.error) for row in result.invalid_rows
        ],
    )


@router.patch("/dataset-examples/{example_id}", response_model=ExampleRead)
def update_example(
    example_id: uuid.UUID,
    payload: ExampleUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> ExampleRead:
    example = datasets.update_example(
        db,
        owner=current_user,
        example_id=example_id,
        question=payload.question,
        expected_answer=payload.expected_answer,
        reference_context=payload.reference_context,
        metadata=payload.metadata,
    )
    return ExampleRead.model_validate(example)


@router.delete("/dataset-examples/{example_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_example(
    example_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> Response:
    datasets.delete_example(db, owner=current_user, example_id=example_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
