"""
Storage service compatibility wrapper.

DEPRECATED: This module is kept for backward compatibility.
New code should use app.services.storage.get_storage_backend() instead.

This wrapper provides the old StorageService interface while using the
new storage backend abstraction layer underneath.
"""

import logging
import warnings
from io import BytesIO
from typing import BinaryIO, Optional

from app.services.storage import get_storage_backend

logger = logging.getLogger(__name__)


class StorageService:
    """
    Legacy storage service wrapper.
    
    DEPRECATED: Use app.services.storage.get_storage_backend() instead.
    
    This class wraps the new storage backend abstraction to maintain
    backward compatibility with existing code.
    """

    def __init__(self):
        """
        Initialize storage service.

        DEPRECATED: Use get_storage_backend() instead.
        """
        warnings.warn(
            "StorageService is deprecated. Use app.services.storage.get_storage_backend() instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        self._backend = get_storage_backend()

    def _run_async(self, coro):
        """
        Run an async coroutine from sync context.

        This creates a new event loop to avoid conflicts with existing loops.
        For use in Celery workers and other truly synchronous contexts.
        """
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()
            asyncio.set_event_loop(None)

    def upload_file(
        self,
        file_data: BinaryIO,
        object_name: str,
        content_type: str = "application/pdf",
        metadata: Optional[dict] = None,
    ) -> tuple[str, int, str]:
        """
        Upload a file to storage.

        Args:
            file_data: File binary data
            object_name: Object name in storage
            content_type: MIME type of the file
            metadata: Optional metadata dictionary

        Returns:
            tuple: (object_path, file_size, checksum)
        """
        return self._run_async(
            self._backend.upload_file(file_data, object_name, content_type, metadata)
        )

    def download_file(self, object_name: str) -> BytesIO:
        """
        Download a file from storage.

        Args:
            object_name: Object name in storage

        Returns:
            BytesIO: File data
        """
        return self._run_async(self._backend.download_file(object_name))

    def delete_file(self, object_name: str) -> bool:
        """
        Delete a file from storage.

        Args:
            object_name: Object name in storage

        Returns:
            bool: True if deleted successfully
        """
        return self._run_async(self._backend.delete_file(object_name))

    def file_exists(self, object_name: str) -> bool:
        """
        Check if a file exists in storage.

        Args:
            object_name: Object name in storage

        Returns:
            bool: True if file exists
        """
        return self._run_async(self._backend.file_exists(object_name))

    def get_presigned_url(
        self, object_name: str, expires_seconds: int = 3600
    ) -> str:
        """
        Generate a presigned URL for temporary file access.

        Args:
            object_name: Object name in storage
            expires_seconds: URL expiration time in seconds

        Returns:
            str: Presigned URL
        """
        return self._run_async(
            self._backend.get_presigned_url(object_name, expires_seconds)
        )


# Global storage service instance
_storage_service: Optional[StorageService] = None


def get_storage_service() -> StorageService:
    """
    Get global storage service instance.
    
    DEPRECATED: Use app.services.storage.get_storage_backend() instead.

    Returns:
        StorageService: Storage service instance
    """
    warnings.warn(
        "get_storage_service() is deprecated. Use app.services.storage.get_storage_backend() instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    global _storage_service
    if _storage_service is None:
        _storage_service = StorageService()
    return _storage_service
