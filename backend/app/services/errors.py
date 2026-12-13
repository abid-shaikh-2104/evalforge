"""Domain-level errors translated to HTTP responses by the API layer."""

from __future__ import annotations


class AppError(Exception):
    status_code = 400
    default_detail = "Request could not be processed"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.default_detail
        super().__init__(self.detail)


class AuthenticationError(AppError):
    status_code = 401
    default_detail = "Invalid credentials"


class ConflictError(AppError):
    status_code = 409
    default_detail = "Resource already exists"


class NotFoundError(AppError):
    status_code = 404
    default_detail = "Resource not found"


class ValidationError(AppError):
    status_code = 422
    default_detail = "Invalid input"


class PayloadTooLargeError(AppError):
    status_code = 413
    default_detail = "File is too large"


class UpstreamProviderError(AppError):
    status_code = 502
    default_detail = "Upstream provider request failed"
