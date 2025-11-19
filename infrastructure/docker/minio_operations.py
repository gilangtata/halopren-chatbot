#!/usr/bin/env python3
"""
MinIO Operations Helper

Provides common S3 operations for the qelas-ai RAG system.
Includes document upload, retrieval, and management functions.

Usage:
    from minio_operations import S3Manager

    manager = S3Manager()
    manager.upload_document('path/to/pdf', 'pdfs/document.pdf')
    manager.list_documents('pdfs/')
"""

import os
import logging
from pathlib import Path
from typing import List, Optional, Tuple
from datetime import datetime
import json

try:
    import boto3
    from botocore.exceptions import ClientError
except ImportError:
    raise ImportError("boto3 is required. Install with: pip install boto3")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class S3Manager:
    """S3-compatible object storage manager for MinIO"""

    def __init__(
        self,
        endpoint_url: Optional[str] = None,
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        bucket_name: Optional[str] = None,
        region: str = 'us-east-1'
    ):
        """
        Initialize S3 Manager

        Args:
            endpoint_url: MinIO endpoint (default from MINIO_API_URL env var)
            access_key: Access key (default from MINIO_ROOT_USER env var)
            secret_key: Secret key (default from MINIO_ROOT_PASSWORD env var)
            bucket_name: Default bucket (default from MINIO_BUCKET_NAME env var)
            region: AWS region (default: us-east-1)
        """
        self.endpoint_url = endpoint_url or os.getenv('MINIO_API_URL', 'http://localhost:9000')
        self.access_key = access_key or os.getenv('MINIO_ROOT_USER', 'minioadmin')
        self.secret_key = secret_key or os.getenv('MINIO_ROOT_PASSWORD', 'minioadmin123')
        self.bucket_name = bucket_name or os.getenv('MINIO_BUCKET_NAME', 'qelas-documents')
        self.region = region

        self.client = boto3.client(
            's3',
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            use_ssl=self.endpoint_url.startswith('https')
        )

        logger.info(f"S3Manager initialized: {self.endpoint_url}")

    def upload_document(
        self,
        local_path: str,
        s3_path: str,
        bucket: Optional[str] = None,
        metadata: Optional[dict] = None
    ) -> bool:
        """
        Upload a document to S3

        Args:
            local_path: Local file path to upload
            s3_path: S3 object path (e.g., 'pdfs/document.pdf')
            bucket: Target bucket (default: configured bucket)
            metadata: Custom metadata dictionary

        Returns:
            bool: True if successful
        """
        bucket = bucket or self.bucket_name
        local_path = Path(local_path)

        if not local_path.exists():
            logger.error(f"File not found: {local_path}")
            return False

        try:
            extra_args = {}

            # Set content type based on file extension
            content_types = {
                '.pdf': 'application/pdf',
                '.txt': 'text/plain',
                '.json': 'application/json',
                '.csv': 'text/csv',
                '.xml': 'application/xml',
                '.html': 'text/html'
            }
            suffix = local_path.suffix.lower()
            content_types[suffix] = content_types.get(suffix, 'application/octet-stream')
            extra_args['ContentType'] = content_types[suffix]

            # Add metadata
            if metadata is None:
                metadata = {}
            metadata.setdefault('uploaded_at', datetime.utcnow().isoformat())
            metadata.setdefault('source_file', local_path.name)
            extra_args['Metadata'] = metadata

            # Upload
            file_size = local_path.stat().st_size
            self.client.upload_file(
                str(local_path),
                bucket,
                s3_path,
                ExtraArgs=extra_args
            )

            logger.info(
                f"Uploaded {local_path.name} ({file_size} bytes) to "
                f"s3://{bucket}/{s3_path}"
            )
            return True

        except ClientError as e:
            logger.error(f"Upload failed: {e}")
            return False

    def upload_text(
        self,
        content: str,
        s3_path: str,
        bucket: Optional[str] = None,
        metadata: Optional[dict] = None
    ) -> bool:
        """
        Upload text content to S3

        Args:
            content: Text content to upload
            s3_path: S3 object path
            bucket: Target bucket (default: configured bucket)
            metadata: Custom metadata dictionary

        Returns:
            bool: True if successful
        """
        bucket = bucket or self.bucket_name

        try:
            if metadata is None:
                metadata = {}
            metadata.setdefault('uploaded_at', datetime.utcnow().isoformat())

            self.client.put_object(
                Bucket=bucket,
                Key=s3_path,
                Body=content.encode('utf-8'),
                ContentType='text/plain',
                Metadata=metadata
            )

            logger.info(f"Uploaded text content to s3://{bucket}/{s3_path}")
            return True

        except ClientError as e:
            logger.error(f"Upload text failed: {e}")
            return False

    def download_document(
        self,
        s3_path: str,
        local_path: str,
        bucket: Optional[str] = None
    ) -> bool:
        """
        Download a document from S3

        Args:
            s3_path: S3 object path
            local_path: Local file path to save to
            bucket: Source bucket (default: configured bucket)

        Returns:
            bool: True if successful
        """
        bucket = bucket or self.bucket_name
        local_path = Path(local_path)

        # Create parent directory if needed
        local_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            self.client.download_file(bucket, s3_path, str(local_path))
            file_size = local_path.stat().st_size

            logger.info(
                f"Downloaded s3://{bucket}/{s3_path} to {local_path} "
                f"({file_size} bytes)"
            )
            return True

        except ClientError as e:
            logger.error(f"Download failed: {e}")
            return False

    def get_object_content(
        self,
        s3_path: str,
        bucket: Optional[str] = None
    ) -> Optional[bytes]:
        """
        Get object content as bytes

        Args:
            s3_path: S3 object path
            bucket: Source bucket (default: configured bucket)

        Returns:
            bytes: Object content or None if failed
        """
        bucket = bucket or self.bucket_name

        try:
            response = self.client.get_object(Bucket=bucket, Key=s3_path)
            content = response['Body'].read()

            logger.info(f"Retrieved content from s3://{bucket}/{s3_path} ({len(content)} bytes)")
            return content

        except ClientError as e:
            logger.error(f"Get object failed: {e}")
            return None

    def list_objects(
        self,
        prefix: str = '',
        bucket: Optional[str] = None,
        recursive: bool = True
    ) -> List[dict]:
        """
        List objects in bucket

        Args:
            prefix: Filter by prefix (e.g., 'pdfs/')
            bucket: Target bucket (default: configured bucket)
            recursive: Include all subfolders

        Returns:
            list: List of object metadata dictionaries
        """
        bucket = bucket or self.bucket_name
        objects = []

        try:
            paginator = self.client.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=bucket, Prefix=prefix)

            for page in pages:
                for obj in page.get('Contents', []):
                    objects.append({
                        'key': obj['Key'],
                        'size': obj['Size'],
                        'modified': obj['LastModified'].isoformat(),
                        'etag': obj['ETag']
                    })

            logger.info(f"Listed {len(objects)} objects from s3://{bucket}/{prefix}")
            return objects

        except ClientError as e:
            logger.error(f"List objects failed: {e}")
            return []

    def delete_object(
        self,
        s3_path: str,
        bucket: Optional[str] = None
    ) -> bool:
        """
        Delete an object from S3

        Args:
            s3_path: S3 object path
            bucket: Target bucket (default: configured bucket)

        Returns:
            bool: True if successful
        """
        bucket = bucket or self.bucket_name

        try:
            self.client.delete_object(Bucket=bucket, Key=s3_path)
            logger.info(f"Deleted s3://{bucket}/{s3_path}")
            return True

        except ClientError as e:
            logger.error(f"Delete failed: {e}")
            return False

    def object_exists(
        self,
        s3_path: str,
        bucket: Optional[str] = None
    ) -> bool:
        """
        Check if object exists

        Args:
            s3_path: S3 object path
            bucket: Target bucket (default: configured bucket)

        Returns:
            bool: True if object exists
        """
        bucket = bucket or self.bucket_name

        try:
            self.client.head_object(Bucket=bucket, Key=s3_path)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                return False
            logger.error(f"Head object failed: {e}")
            return False

    def get_object_metadata(
        self,
        s3_path: str,
        bucket: Optional[str] = None
    ) -> Optional[dict]:
        """
        Get object metadata

        Args:
            s3_path: S3 object path
            bucket: Target bucket (default: configured bucket)

        Returns:
            dict: Metadata dictionary or None if failed
        """
        bucket = bucket or self.bucket_name

        try:
            response = self.client.head_object(Bucket=bucket, Key=s3_path)
            metadata = {
                'size': response.get('ContentLength'),
                'content_type': response.get('ContentType'),
                'modified': response.get('LastModified').isoformat(),
                'etag': response.get('ETag'),
                'custom_metadata': response.get('Metadata', {})
            }

            logger.info(f"Retrieved metadata for s3://{bucket}/{s3_path}")
            return metadata

        except ClientError as e:
            logger.error(f"Get metadata failed: {e}")
            return None

    def generate_presigned_url(
        self,
        s3_path: str,
        expiration: int = 3600,
        bucket: Optional[str] = None
    ) -> Optional[str]:
        """
        Generate presigned URL for temporary access

        Args:
            s3_path: S3 object path
            expiration: URL expiration time in seconds (default: 1 hour)
            bucket: Target bucket (default: configured bucket)

        Returns:
            str: Presigned URL or None if failed
        """
        bucket = bucket or self.bucket_name

        try:
            url = self.client.generate_presigned_url(
                'get_object',
                Params={'Bucket': bucket, 'Key': s3_path},
                ExpiresIn=expiration
            )

            logger.info(f"Generated presigned URL for s3://{bucket}/{s3_path}")
            return url

        except ClientError as e:
            logger.error(f"Generate presigned URL failed: {e}")
            return None

    def copy_object(
        self,
        source_path: str,
        dest_path: str,
        source_bucket: Optional[str] = None,
        dest_bucket: Optional[str] = None
    ) -> bool:
        """
        Copy object within or between buckets

        Args:
            source_path: Source S3 object path
            dest_path: Destination S3 object path
            source_bucket: Source bucket (default: configured bucket)
            dest_bucket: Destination bucket (default: configured bucket)

        Returns:
            bool: True if successful
        """
        source_bucket = source_bucket or self.bucket_name
        dest_bucket = dest_bucket or self.bucket_name

        try:
            self.client.copy_object(
                CopySource={'Bucket': source_bucket, 'Key': source_path},
                Bucket=dest_bucket,
                Key=dest_path
            )

            logger.info(
                f"Copied s3://{source_bucket}/{source_path} to "
                f"s3://{dest_bucket}/{dest_path}"
            )
            return True

        except ClientError as e:
            logger.error(f"Copy failed: {e}")
            return False


# Example usage
if __name__ == '__main__':
    # Initialize manager
    manager = S3Manager()

    # Example: Upload a text document
    print("\n=== Upload Example ===")
    manager.upload_text(
        "This is a test document content",
        "documents/test.txt",
        metadata={'document_type': 'test', 'category': 'examples'}
    )

    # Example: List documents
    print("\n=== List Documents ===")
    documents = manager.list_objects('documents/')
    for doc in documents:
        print(f"  {doc['key']} - {doc['size']} bytes")

    # Example: Get object metadata
    print("\n=== Object Metadata ===")
    metadata = manager.get_object_metadata('documents/test.txt')
    if metadata:
        print(f"  Size: {metadata['size']} bytes")
        print(f"  Type: {metadata['content_type']}")
        print(f"  Modified: {metadata['modified']}")

    # Example: Generate presigned URL
    print("\n=== Presigned URL ===")
    url = manager.generate_presigned_url('documents/test.txt', expiration=7200)
    if url:
        print(f"  Valid for 2 hours: {url[:50]}...")

    # Example: Download document
    print("\n=== Download Example ===")
    manager.download_document(
        'documents/test.txt',
        '/tmp/downloaded_test.txt'
    )
