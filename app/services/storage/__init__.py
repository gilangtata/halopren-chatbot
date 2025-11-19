"""
Storage backend abstraction layer.

Provides a unified interface for different storage backends (MinIO, S3, etc.).
"""

from app.services.storage.base import StorageBackend
from app.services.storage.factory import get_storage_backend

__all__ = ["StorageBackend", "get_storage_backend"]
