"""Storage factory."""

from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.storage.base import ObjectStorage, StorageError
from app.storage.s3 import S3Storage

__all__ = ["ObjectStorage", "StorageError", "get_storage"]


@lru_cache
def get_storage() -> ObjectStorage:
    return S3Storage(get_settings())
