"""Application-level exceptions, mapped to HTTP responses in app.main."""
from __future__ import annotations


class AppError(Exception):
    """Base class for all handled application errors."""

    http_status: int = 500
    code: str = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ValidationError(AppError):
    """Raised when untrusted input (an uploaded file, a request payload) fails validation."""

    http_status = 422
    code = "validation_error"


class NotFoundError(AppError):
    """Raised when a requested claim/evidence/analysis record does not exist."""

    http_status = 404
    code = "not_found"


class StorageError(AppError):
    """Raised when reading/writing evidence files on disk fails unexpectedly."""

    http_status = 500
    code = "storage_error"
