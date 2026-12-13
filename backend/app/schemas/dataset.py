"""Dataset and example schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Dataset name must not be blank")
        return name


class DatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if not name:
            raise ValueError("Dataset name must not be blank")
        return name


class DatasetRead(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    example_count: int
    created_at: datetime
    updated_at: datetime


class ExampleCreate(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    expected_answer: str = Field(min_length=1, max_length=10000)
    reference_context: str | None = Field(default=None, max_length=20000)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("question", "expected_answer")
    @classmethod
    def required_text_must_not_be_blank(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Value must not be blank")
        return text


class ExampleUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=1, max_length=4000)
    expected_answer: str | None = Field(default=None, min_length=1, max_length=10000)
    reference_context: str | None = Field(default=None, max_length=20000)
    metadata: dict[str, Any] | None = None

    @field_validator("question", "expected_answer")
    @classmethod
    def optional_text_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        if not text:
            raise ValueError("Value must not be blank")
        return text


class ExampleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    question: str
    expected_answer: str
    reference_context: str | None
    metadata: dict[str, Any] = Field(validation_alias="example_metadata")
    created_at: datetime
    updated_at: datetime


class ImportRowErrorRead(BaseModel):
    row: int
    error: str


class ImportResultRead(BaseModel):
    total_rows: int
    imported: int
    skipped_duplicates: int
    invalid_row_count: int
    invalid_rows: list[ImportRowErrorRead]
