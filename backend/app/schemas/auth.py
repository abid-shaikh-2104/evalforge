"""Authentication and user schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class DemoSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    demo: bool = True
    read_only: bool = True


class DemoStatusResponse(BaseModel):
    enabled: bool
    seeded: bool
    read_only: bool
    registration_enabled: bool
    demo_email: str | None = None
    message: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    is_active: bool
    is_demo: bool
    created_at: datetime
