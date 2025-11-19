"""
Abstract base class for storage backends.

Defines the interface that all storage backend implementations must follow.
This allows switching between different storage providers (MinIO, AWS S3,
DigitalOcean Spaces, etc.) without changing application code.
"""

from abc import ABC, abstractmethod
from typing import BinaryIO, Dict, Optional


class StorageBackend(ABC):
    """
    Abstract interface for S3-compatible storage backends.
    
    All storage backend implementations must inherit from this class and
    implement all abstract methods. This ensures a consistent interface
    across different storage providers.
    
    Extension Point:
    ---------------
    Developers can create custom storage backends by:
    1. Inheriting from this class
    2. Implementing all abstract methods
    3. Registering the backend in the factory function
    
    Example:
    --------
    ```python
    class CustomStorage(StorageBackend):
        async def upload_file(self, file_data, object_name, **kwargs):
            # Custom implementation
            pass
        
        # ... implement other methods
    ```
    """
    
    @abstractmethod
    async def upload_file(
        self,
        file_data: BinaryIO,
        object_name: str,
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, str]] = None,
    ) -> tuple[str, int, str]:
        """
        Upload a file to storage.
        
        Args:
            file_data: Binary file data stream
            object_name: Name/path for the object in storage
            content_type: MIME type of the file (default: application/octet-stream)
            metadata: Optional metadata dictionary to attach to the object
        
        Returns:
            tuple: (storage_path, file_size, checksum)
                - storage_path: Full path/URL to the stored object
                - file_size: Size of the uploaded file in bytes
                - checksum: SHA256 checksum of the file content
        
        Raises:
            StorageError: If upload fails
        """
        pass
    
    @abstractmethod
    async def download_file(self, object_name: str) -> BinaryIO:
        """
        Download a file from storage.
        
        Args:
            object_name: Name/path of the object in storage
        
        Returns:
            BinaryIO: File data as a binary stream
        
        Raises:
            StorageError: If download fails or object doesn't exist
        """
        pass
    
    @abstractmethod
    async def delete_file(self, object_name: str) -> bool:
        """
        Delete a file from storage.
        
        Args:
            object_name: Name/path of the object in storage
        
        Returns:
            bool: True if deletion was successful, False otherwise
        
        Raises:
            StorageError: If deletion fails
        """
        pass
    
    @abstractmethod
    async def file_exists(self, object_name: str) -> bool:
        """
        Check if a file exists in storage.
        
        Args:
            object_name: Name/path of the object in storage
        
        Returns:
            bool: True if file exists, False otherwise
        """
        pass
    
    @abstractmethod
    async def get_presigned_url(
        self,
        object_name: str,
        expires_seconds: int = 3600,
    ) -> str:
        """
        Generate a presigned URL for temporary file access.
        
        Presigned URLs allow temporary access to private objects without
        requiring authentication. Useful for sharing files with external
        users or services.
        
        Args:
            object_name: Name/path of the object in storage
            expires_seconds: URL expiration time in seconds (default: 3600 = 1 hour)
        
        Returns:
            str: Presigned URL that can be used to access the object
        
        Raises:
            StorageError: If URL generation fails
        """
        pass
    
    @abstractmethod
    async def check_health(self) -> bool:
        """
        Check storage backend connectivity and health.
        
        This method should verify that the storage backend is accessible
        and functioning properly. Used by health check endpoints to monitor
        system status.
        
        Returns:
            bool: True if storage backend is healthy and accessible, False otherwise
        """
        pass
