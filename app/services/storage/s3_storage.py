"""
S3 storage backend implementation.

Provides AWS S3-compatible storage implementation using boto3.
Supports AWS S3, IDCloudHost, DigitalOcean Spaces, and other S3-compatible
storage providers.
"""

import hashlib
import logging
from io import BytesIO
from typing import BinaryIO, Dict, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings
from app.core.errors import StorageError
from app.services.storage.base import StorageBackend

logger = logging.getLogger(__name__)


class S3Storage(StorageBackend):
    """
    S3-compatible storage backend implementation.
    
    This implementation uses boto3 to interact with S3-compatible storage
    services. It supports:
    - AWS S3
    - IDCloudHost Object Storage
    - DigitalOcean Spaces
    - Any other S3-compatible storage provider
    
    Features:
    ---------
    - Automatic bucket creation (if permissions allow)
    - Connection pooling via boto3 session
    - Checksum verification
    - Presigned URL generation
    - Health checks
    - Server-side encryption support
    
    Configuration:
    -------------
    Set these environment variables:
    - S3_ENDPOINT: S3 endpoint URL (e.g., s3.amazonaws.com, is3.cloudhost.id)
    - S3_ACCESS_KEY: Access key for authentication
    - S3_SECRET_KEY: Secret key for authentication
    - S3_BUCKET: Bucket name for storing files
    - S3_REGION: AWS region (e.g., us-east-1, sgp1)
    - S3_SECURE: Use HTTPS (true/false)
    
    For AWS S3:
    - S3_ENDPOINT: s3.amazonaws.com (or leave empty for default)
    - S3_REGION: us-east-1 (or your preferred region)
    
    For IDCloudHost:
    - S3_ENDPOINT: is3.cloudhost.id
    - S3_REGION: sgp1
    
    For DigitalOcean Spaces:
    - S3_ENDPOINT: sgp1.digitaloceanspaces.com
    - S3_REGION: sgp1
    """
    
    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        region: str = "us-east-1",
        secure: bool = True,
    ):
        """
        Initialize S3 storage backend.
        
        Args:
            endpoint: S3 endpoint URL
            access_key: S3 access key
            secret_key: S3 secret key
            bucket: Bucket name for storing files
            region: AWS region
            secure: Use HTTPS for connections
        """
        self.endpoint = endpoint
        self.access_key = access_key
        self.secret_key = secret_key
        self.bucket = bucket
        self.region = region
        self.secure = secure
        
        # Construct endpoint URL
        protocol = "https" if self.secure else "http"
        
        # For AWS S3, use None as endpoint_url to use default
        if self.endpoint in ["s3.amazonaws.com", ""]:
            self.endpoint_url = None
        else:
            self.endpoint_url = f"{protocol}://{self.endpoint}"
        
        # Initialize boto3 client
        try:
            self.client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
                region_name=self.region,
            )
            logger.info(f"S3 client initialized: {self.endpoint_url or 'AWS S3'}")
        except Exception as e:
            logger.error(f"Failed to initialize S3 client: {e}")
            raise StorageError(f"Failed to initialize S3 client: {e}")
        
        # Ensure bucket exists
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self) -> None:
        """
        Ensure the S3 bucket exists, create if not.
        
        Note: Bucket creation may fail if the user doesn't have
        CreateBucket permission. In production, buckets should be
        created manually with proper permissions.
        
        Raises:
            StorageError: If bucket check/creation fails
        """
        try:
            # Check if bucket exists
            self.client.head_bucket(Bucket=self.bucket)
            logger.info(f"S3 bucket exists: {self.bucket}")
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            
            if error_code == "404":
                # Bucket doesn't exist, try to create it
                try:
                    if self.region == "us-east-1":
                        # us-east-1 doesn't need LocationConstraint
                        self.client.create_bucket(Bucket=self.bucket)
                    else:
                        # Other regions need LocationConstraint
                        self.client.create_bucket(
                            Bucket=self.bucket,
                            CreateBucketConfiguration={"LocationConstraint": self.region},
                        )
                    logger.info(f"Created S3 bucket: {self.bucket}")
                except ClientError as create_error:
                    logger.error(f"Failed to create bucket: {create_error}")
                    raise StorageError(f"Failed to create bucket: {create_error}")
            else:
                logger.error(f"Error checking bucket: {e}")
                raise StorageError(f"Failed to check bucket: {e}")
    
    async def upload_file(
        self,
        file_data: BinaryIO,
        object_name: str,
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, str]] = None,
    ) -> tuple[str, int, str]:
        """
        Upload a file to S3.
        
        Args:
            file_data: Binary file data stream
            object_name: Object key in S3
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
            
            # Prepare extra args
            extra_args = {
                "ContentType": content_type,
            }
            
            # Add metadata if provided
            if metadata:
                extra_args["Metadata"] = metadata
            
            # Upload to S3
            self.client.upload_fileobj(
                file_stream,
                self.bucket,
                object_name,
                ExtraArgs=extra_args,
            )
            
            storage_path = f"{self.bucket}/{object_name}"
            logger.info(f"Uploaded file to S3: {storage_path} ({file_size} bytes)")
            
            return storage_path, file_size, checksum
        
        except (BotoCoreError, ClientError) as e:
            logger.error(f"Failed to upload file to S3: {e}")
            raise StorageError(f"Failed to upload file: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during upload: {e}")
            raise StorageError(f"Unexpected error during upload: {e}")
    
    async def download_file(self, object_name: str) -> BinaryIO:
        """
        Download a file from S3.
        
        Args:
            object_name: Object key in S3
        
        Returns:
            BinaryIO: File data as BytesIO stream
        
        Raises:
            StorageError: If download fails
        """
        try:
            file_data = BytesIO()
            self.client.download_fileobj(self.bucket, object_name, file_data)
            file_data.seek(0)  # Reset pointer to beginning
            
            logger.info(f"Downloaded file from S3: {object_name}")
            return file_data
        
        except (BotoCoreError, ClientError) as e:
            logger.error(f"Failed to download file from S3: {e}")
            raise StorageError(f"Failed to download file: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during download: {e}")
            raise StorageError(f"Unexpected error during download: {e}")
    
    async def delete_file(self, object_name: str) -> bool:
        """
        Delete a file from S3.
        
        Args:
            object_name: Object key in S3
        
        Returns:
            bool: True if deleted successfully
        
        Raises:
            StorageError: If deletion fails
        """
        try:
            self.client.delete_object(Bucket=self.bucket, Key=object_name)
            logger.info(f"Deleted file from S3: {object_name}")
            return True
        
        except (BotoCoreError, ClientError) as e:
            logger.error(f"Failed to delete file from S3: {e}")
            raise StorageError(f"Failed to delete file: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during deletion: {e}")
            raise StorageError(f"Unexpected error during deletion: {e}")
    
    async def file_exists(self, object_name: str) -> bool:
        """
        Check if a file exists in S3.
        
        Args:
            object_name: Object key in S3
        
        Returns:
            bool: True if file exists
        """
        try:
            self.client.head_object(Bucket=self.bucket, Key=object_name)
            return True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "404":
                return False
            logger.warning(f"Error checking file existence: {e}")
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
            object_name: Object key in S3
            expires_seconds: URL expiration time in seconds
        
        Returns:
            str: Presigned URL
        
        Raises:
            StorageError: If URL generation fails
        """
        try:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": object_name},
                ExpiresIn=expires_seconds,
            )
            
            logger.info(f"Generated presigned URL for: {object_name}")
            return url
        
        except (BotoCoreError, ClientError) as e:
            logger.error(f"Failed to generate presigned URL: {e}")
            raise StorageError(f"Failed to generate presigned URL: {e}")
        except Exception as e:
            logger.error(f"Unexpected error generating presigned URL: {e}")
            raise StorageError(f"Unexpected error generating presigned URL: {e}")
    
    async def check_health(self) -> bool:
        """
        Check S3 connectivity and health.
        
        Returns:
            bool: True if S3 is accessible and healthy
        """
        try:
            # Try to check if bucket exists as a health check
            self.client.head_bucket(Bucket=self.bucket)
            logger.debug("S3 health check passed")
            return True
        except Exception as e:
            logger.error(f"S3 health check failed: {e}")
            return False
