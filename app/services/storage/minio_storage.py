"""
MinIO storage backend implementation.

Provides MinIO-specific implementation of the StorageBackend interface.
MinIO is an S3-compatible object storage server, ideal for development
and self-hosted deployments.
"""

import hashlib
import logging
from io import BytesIO
from typing import BinaryIO, Dict, Optional

from minio import Minio
from minio.error import S3Error

from app.core.config import settings
from app.core.errors import StorageError
from app.services.storage.base import StorageBackend

logger = logging.getLogger(__name__)


class MinIOStorage(StorageBackend):
    """
    MinIO storage backend implementation.
    
    This implementation uses the MinIO Python client to interact with
    MinIO object storage. MinIO is S3-compatible, making it easy to
    switch to AWS S3 or other S3-compatible services in production.
    
    Features:
    ---------
    - Automatic bucket creation
    - Connection pooling via MinIO client
    - Checksum verification
    - Presigned URL generation
    - Health checks
    
    Configuration:
    -------------
    Set these environment variables:
    - MINIO_ENDPOINT: MinIO server endpoint (e.g., localhost:9000)
    - MINIO_ACCESS_KEY: Access key for authentication
    - MINIO_SECRET_KEY: Secret key for authentication
    - MINIO_BUCKET: Bucket name for storing files
    - MINIO_SECURE: Use HTTPS (true/false)
    """
    
    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
    ):
        """
        Initialize MinIO storage backend.
        
        Args:
            endpoint: MinIO server endpoint (host:port)
            access_key: MinIO access key
            secret_key: MinIO secret key
            bucket: Bucket name for storing files
            secure: Use HTTPS for connections
        """
        self.endpoint = endpoint
        self.access_key = access_key
        self.secret_key = secret_key
        self.bucket = bucket
        self.secure = secure
        
        # Initialize MinIO client with connection pooling
        try:
            self.client = Minio(
                endpoint=self.endpoint,
                access_key=self.access_key,
                secret_key=self.secret_key,
                secure=self.secure,
            )
            logger.info(f"MinIO client initialized: {self.endpoint}")
        except Exception as e:
            logger.error(f"Failed to initialize MinIO client: {e}")
            raise StorageError(f"Failed to initialize MinIO client: {e}")
        
        # Ensure bucket exists
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self) -> None:
        """
        Ensure the MinIO bucket exists, create if not.
        
        Raises:
            StorageError: If bucket creation fails
        """
        try:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
                logger.info(f"Created MinIO bucket: {self.bucket}")
            else:
                logger.info(f"MinIO bucket exists: {self.bucket}")
        except S3Error as e:
            logger.error(f"Error ensuring bucket exists: {e}")
            raise StorageError(f"Failed to ensure bucket exists: {e}")
    
    async def upload_file(
        self,
        file_data: BinaryIO,
        object_name: str,
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, str]] = None,
    ) -> tuple[str, int, str]:
        """
        Upload a file to MinIO.
        
        Args:
            file_data: Binary file data stream
            object_name: Object name in MinIO
            content_type: MIME type of the file
            metadata: Optional metadata dictionary
        
        Returns:
            tuple: (storage_path, file_size, checksum)
        
        Raises:
            StorageError: If upload fails
        """
        try:
            # Read file data and calculate checksum
            file_bytes = file_data.read()
            file_size = len(file_bytes)
            checksum = hashlib.sha256(file_bytes).hexdigest()
            
            # Reset file pointer for upload
            file_stream = BytesIO(file_bytes)
            
            # Upload to MinIO
            self.client.put_object(
                bucket_name=self.bucket,
                object_name=object_name,
                data=file_stream,
                length=file_size,
                content_type=content_type,
                metadata=metadata or {},
            )
            
            storage_path = f"{self.bucket}/{object_name}"
            logger.info(f"Uploaded file to MinIO: {storage_path} ({file_size} bytes)")
            
            return storage_path, file_size, checksum
        
        except S3Error as e:
            logger.error(f"Failed to upload file to MinIO: {e}")
            raise StorageError(f"Failed to upload file: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during upload: {e}")
            raise StorageError(f"Unexpected error during upload: {e}")
    
    async def download_file(self, object_name: str) -> BinaryIO:
        """
        Download a file from MinIO.
        
        Args:
            object_name: Object name in MinIO
        
        Returns:
            BinaryIO: File data as BytesIO stream
        
        Raises:
            StorageError: If download fails
        """
        try:
            response = self.client.get_object(self.bucket, object_name)
            file_data = BytesIO(response.read())
            response.close()
            response.release_conn()
            
            logger.info(f"Downloaded file from MinIO: {object_name}")
            return file_data
        
        except S3Error as e:
            logger.error(f"Failed to download file from MinIO: {e}")
            raise StorageError(f"Failed to download file: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during download: {e}")
            raise StorageError(f"Unexpected error during download: {e}")
    
    async def delete_file(self, object_name: str) -> bool:
        """
        Delete a file from MinIO.
        
        Args:
            object_name: Object name in MinIO
        
        Returns:
            bool: True if deleted successfully
        
        Raises:
            StorageError: If deletion fails
        """
        try:
            self.client.remove_object(self.bucket, object_name)
            logger.info(f"Deleted file from MinIO: {object_name}")
            return True
        
        except S3Error as e:
            logger.error(f"Failed to delete file from MinIO: {e}")
            raise StorageError(f"Failed to delete file: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during deletion: {e}")
            raise StorageError(f"Unexpected error during deletion: {e}")
    
    async def file_exists(self, object_name: str) -> bool:
        """
        Check if a file exists in MinIO.
        
        Args:
            object_name: Object name in MinIO
        
        Returns:
            bool: True if file exists
        """
        try:
            self.client.stat_object(self.bucket, object_name)
            return True
        except S3Error:
            return False
        except Exception as e:
            logger.warning(f"Error checking file existence: {e}")
            return False
    
    async def get_presigned_url(
        self,
        object_name: str,
        expires_seconds: int = 3600,
    ) -> str:
        """
        Generate a presigned URL for temporary file access.
        
        Args:
            object_name: Object name in MinIO
            expires_seconds: URL expiration time in seconds
        
        Returns:
            str: Presigned URL
        
        Raises:
            StorageError: If URL generation fails
        """
        try:
            from datetime import timedelta
            
            url = self.client.presigned_get_object(
                self.bucket,
                object_name,
                expires=timedelta(seconds=expires_seconds),
            )
            
            logger.info(f"Generated presigned URL for: {object_name}")
            return url
        
        except S3Error as e:
            logger.error(f"Failed to generate presigned URL: {e}")
            raise StorageError(f"Failed to generate presigned URL: {e}")
        except Exception as e:
            logger.error(f"Unexpected error generating presigned URL: {e}")
            raise StorageError(f"Unexpected error generating presigned URL: {e}")
    
    async def check_health(self) -> bool:
        """
        Check MinIO connectivity and health.
        
        Returns:
            bool: True if MinIO is accessible and healthy
        """
        try:
            # Try to check if bucket exists as a health check
            self.client.bucket_exists(self.bucket)
            logger.debug("MinIO health check passed")
            return True
        except Exception as e:
            logger.error(f"MinIO health check failed: {e}")
            return False
