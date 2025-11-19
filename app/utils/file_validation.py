"""
File validation utilities for document upload.

Provides validation for file size, MIME type, and filename sanitization.
"""

import mimetypes
import re
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, UploadFile, status


# Constants
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
}
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx"}


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent path traversal and other security issues.

    Args:
        filename: Original filename

    Returns:
        str: Sanitized filename

    Raises:
        HTTPException: 400 if filename is invalid
    """
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename cannot be empty",
        )

    # Get the base filename without path components
    filename = Path(filename).name

    # Remove any non-alphanumeric characters except dots, hyphens, underscores
    sanitized = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)

    # Remove consecutive dots (potential path traversal)
    sanitized = re.sub(r"\.{2,}", ".", sanitized)

    # Ensure filename is not too long (255 chars max)
    if len(sanitized) > 255:
        # Keep extension and truncate name
        stem = Path(sanitized).stem[:240]
        suffix = Path(sanitized).suffix
        sanitized = f"{stem}{suffix}"

    # Ensure filename is not empty after sanitization
    if not sanitized or sanitized in (".", ".."):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename after sanitization",
        )

    return sanitized


def validate_file_extension(filename: str) -> None:
    """
    Validate file extension.

    Args:
        filename: Filename to validate

    Raises:
        HTTPException: 400 if extension is not allowed
    """
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not allowed. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}",
        )


def validate_mime_type(content_type: str) -> None:
    """
    Validate MIME type.

    Args:
        content_type: MIME type to validate

    Raises:
        HTTPException: 400 if MIME type is not allowed
    """
    if content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME type not allowed. Allowed types: {', '.join(ALLOWED_MIME_TYPES)}",
        )


async def validate_file_size(file: UploadFile) -> int:
    """
    Validate file size by reading the file.

    Args:
        file: Uploaded file

    Returns:
        int: File size in bytes

    Raises:
        HTTPException: 413 if file is too large
    """
    # Read file to check size
    file_bytes = await file.read()
    file_size = len(file_bytes)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {MAX_FILE_SIZE / (1024*1024):.1f} MB",
        )

    # Reset file pointer for later reading
    await file.seek(0)

    return file_size


def detect_mime_type(filename: str, file_data: bytes) -> str:
    """
    Detect MIME type from filename and file signature (magic bytes).

    Args:
        filename: Filename
        file_data: First few bytes of file

    Returns:
        str: Detected MIME type
    """
    # Check file signature (magic bytes)
    if file_data.startswith(b"%PDF"):
        return "application/pdf"
    elif file_data.startswith(b"PK\x03\x04"):
        # Could be .docx or other zip-based formats
        if filename.lower().endswith(".docx"):
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    # Fallback to mimetypes module
    guessed_type, _ = mimetypes.guess_type(filename)
    if guessed_type:
        return guessed_type

    # Default to PDF if we can't determine
    return "application/pdf"


async def validate_upload_file(file: UploadFile) -> tuple[str, str, int]:
    """
    Comprehensive file validation for uploads.

    Args:
        file: Uploaded file

    Returns:
        tuple: (sanitized_filename, mime_type, file_size)

    Raises:
        HTTPException: If validation fails
    """
    # Sanitize filename
    sanitized_filename = sanitize_filename(file.filename)

    # Validate extension
    validate_file_extension(sanitized_filename)

    # Validate file size
    file_size = await validate_file_size(file)

    # Read first bytes to detect MIME type
    first_bytes = await file.read(8)
    await file.seek(0)

    # Detect and validate MIME type
    mime_type = detect_mime_type(sanitized_filename, first_bytes)
    validate_mime_type(mime_type)

    return sanitized_filename, mime_type, file_size


def generate_unique_filename(user_id: int, original_filename: str) -> str:
    """
    Generate unique filename with user ID and timestamp.

    Args:
        user_id: User ID
        original_filename: Original filename

    Returns:
        str: Unique filename
    """
    from datetime import datetime
    import uuid

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    extension = Path(original_filename).suffix

    return f"user_{user_id}/{timestamp}_{unique_id}{extension}"
