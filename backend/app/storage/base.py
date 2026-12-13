"""Object storage abstraction for original document files."""

from __future__ import annotations

from typing import Protocol


class StorageError(Exception):
    """Raised when an object cannot be stored or retrieved."""


class ObjectStorage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store ``data`` under ``key``."""

    def get(self, key: str) -> bytes:
        """Return the bytes stored under ``key``."""

    def delete(self, key: str) -> None:
        """Delete ``key`` if it exists."""
