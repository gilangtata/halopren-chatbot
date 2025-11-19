"""
Storage backend factory.

Provides factory function to instantiate the appropriate storage backend
based on configuration. This allows switching between MinIO and S3 without
code changes.
"""

import logging
from typing import Optional

from app.core.config import settings
from app.core.errors import ConfigurationException
from app.services.storage.base import StorageBackend
from app.services.storage.minio_storage import MinIOStorage
from app.services.storage.s3_storage import S3Storage

logger = logging.getLogger(__name__)

# Global storage backend instance (singleton)
_storage_backend: Optional[StorageBackend] = None


def get_storage_backend() -> StorageBackend:
    """
    Factory function to get storage backend based on configuration.
    
    This function reads the STORAGE_BACKEND environment variable and
    instantiates the appropriate storage backend implementation.
    
    Supported backends:
    - "minio": MinIO storage (development, self-hosted)
    - "s3": S3-compatible storage (AWS S3, IDCloudHost, DigitalOcean Spaces)
    
    The storage backend is created as a singleton - subsequent calls
    return the same instance.
    
    Configuration:
    -------------
    Set STORAGE_BACKEND environment variable to "minio" or "s3".
    
    For MinIO (STORAGE_BACKEND=minio):
    - MINIO_ENDPOINT: MinIO server endpoint (e.g., localhost:9000)
    - MINIO_ACCESS_KEY: Access key
    - MINIO_SECRET_KEY: Secret key
    - MINIO_BUCKET: Bucket name
    - MINIO_SECURE: Use HTTPS (true/false)
    
    For S3 (STORAGE_BACKEND=s3):
    - S3_ENDPOINT: S3 endpoint (e.g., s3.amazonaws.com, is3.cloudhost.id)
    - S3_ACCESS_KEY: Access key
    - S3_SECRET_KEY: Secret key
    - S3_BUCKET: Bucket name
    - S3_REGION: AWS region (e.g., us-east-1)
    - S3_SECURE: Use HTTPS (true/false)
    
    Returns:
        StorageBackend: Configured storage backend instance
    
    Raises:
        ConfigurationException: If storage backend is not configured or unknown
    
    Example:
    --------
    ```python
    from app.services.storage import get_storage_backend
    
    storage = get_storage_backend()
    
    # Upload file
    with open("document.pdf", "rb") as f:
        path, size, checksum = await storage.upload_file(
            f, "documents/doc123.pdf", "application/pdf"
        )
    
    # Download file
    file_data = await storage.download_file("documents/doc123.pdf")
    
    # Check health
    is_healthy = await storage.check_health()
    ```
    
    Extension Point:
    ---------------
    To add a custom storage backend:
    1. Create a new class implementing StorageBackend interface
    2. Add a new elif branch in this function
    3. Update configuration documentation
    
    ```python
    elif backend_type == "custom":
        return CustomStorage(
            endpoint=settings.custom_endpoint,
            # ... other config
        )
    ```
    """
    global _storage_backend
    
    # Return existing instance if already created
    if _storage_backend is not None:
        return _storage_backend
    
    backend_type = settings.storage_backend.lower()
    
    logger.info(f"Initializing storage backend: {backend_type}")
    
    try:
        if backend_type == "minio":
            # Initialize MinIO storage
            _storage_backend = MinIOStorage(
                endpoint=settings.minio_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                bucket=settings.minio_bucket,
                secure=settings.minio_secure,
            )
            logger.info("MinIO storage backend initialized successfully")
        
        elif backend_type == "s3":
            # Initialize S3 storage
            _storage_backend = S3Storage(
                endpoint=settings.s3_endpoint,
                access_key=settings.s3_access_key,
                secret_key=settings.s3_secret_key,
                bucket=settings.s3_bucket,
                region=settings.s3_region,
                secure=settings.s3_secure,
            )
            logger.info("S3 storage backend initialized successfully")
        
        else:
            # Unknown storage backend
            raise ConfigurationException(
                f"Unknown storage backend: {backend_type}. "
                f"Supported backends: minio, s3",
                details={
                    "storage_backend": backend_type,
                    "supported_backends": ["minio", "s3"],
                },
            )
        
        return _storage_backend
    
    except ConfigurationException:
        # Re-raise configuration exceptions
        raise
    except Exception as e:
        # Wrap other exceptions in ConfigurationException
        logger.error(f"Failed to initialize storage backend: {e}")
        raise ConfigurationException(
            f"Failed to initialize {backend_type} storage backend: {e}",
            details={
                "storage_backend": backend_type,
                "error": str(e),
            },
        )


def reset_storage_backend() -> None:
    """
    Reset the global storage backend instance.
    
    This function is primarily used for testing to force recreation
    of the storage backend with different configuration.
    
    Warning: This should not be used in production code.
    """
    global _storage_backend
    _storage_backend = None
    logger.info("Storage backend instance reset")
