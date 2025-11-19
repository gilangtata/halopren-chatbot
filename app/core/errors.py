"""
Custom exception classes for the FastAPI application.

Provides unified error response format and specific exception types
for different error scenarios.
"""

from typing import Any, Optional

from fastapi import status


class AppException(Exception):
    """
    Base application exception.

    All custom exceptions should inherit from this class to ensure
    consistent error handling and response formatting.

    Attributes:
        message: Human-readable error message
        error_code: Machine-readable error code (e.g., "VALIDATION_ERROR")
        status_code: HTTP status code
        details: Additional error details (optional)
    """

    def __init__(
        self,
        message: str,
        error_code: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[dict] = None,
    ):
        """
        Initialize application exception.

        Args:
            message: Human-readable error message
            error_code: Machine-readable error code
            status_code: HTTP status code (default: 500)
            details: Additional error context (optional)
        """
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)

    def __str__(self) -> str:
        """String representation of the exception."""
        return f"{self.error_code}: {self.message}"

    def __repr__(self) -> str:
        """Developer-friendly representation."""
        return (
            f"{self.__class__.__name__}("
            f"message={self.message!r}, "
            f"error_code={self.error_code!r}, "
            f"status_code={self.status_code}, "
            f"details={self.details!r})"
        )


# ============================================================================
# Validation Exceptions
# ============================================================================


class ValidationException(AppException):
    """
    Validation error exception.

    Raised when input validation fails (e.g., invalid request data,
    constraint violations, business rule violations).

    HTTP Status: 400 Bad Request
    """

    def __init__(self, message: str, details: Optional[dict] = None):
        """
        Initialize validation exception.

        Args:
            message: Description of validation failure
            details: Additional validation error details
        """
        super().__init__(
            message=message,
            error_code="VALIDATION_ERROR",
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details,
        )


# ============================================================================
# Resource Exceptions
# ============================================================================


class ResourceNotFoundException(AppException):
    """
    Resource not found exception.

    Raised when a requested resource does not exist in the database
    or storage system.

    HTTP Status: 404 Not Found
    """

    def __init__(self, resource: str, resource_id: Any, details: Optional[dict] = None):
        """
        Initialize resource not found exception.

        Args:
            resource: Type of resource (e.g., "Document", "User")
            resource_id: ID of the resource that was not found
            details: Additional context
        """
        super().__init__(
            message=f"{resource} with ID {resource_id} not found",
            error_code="RESOURCE_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
            details=details or {"resource": resource, "resource_id": resource_id},
        )


class ResourceAlreadyExistsException(AppException):
    """
    Resource already exists exception.

    Raised when attempting to create a resource that already exists
    (e.g., duplicate email, username).

    HTTP Status: 409 Conflict
    """

    def __init__(self, resource: str, identifier: str, details: Optional[dict] = None):
        """
        Initialize resource already exists exception.

        Args:
            resource: Type of resource (e.g., "User", "Document")
            identifier: Identifying information (e.g., "email: user@example.com")
            details: Additional context
        """
        super().__init__(
            message=f"{resource} already exists: {identifier}",
            error_code="RESOURCE_ALREADY_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
            details=details or {"resource": resource, "identifier": identifier},
        )


# ============================================================================
# Authentication & Authorization Exceptions
# ============================================================================


class AuthenticationException(AppException):
    """
    Authentication failure exception.

    Raised when authentication fails (e.g., invalid credentials,
    expired token).

    HTTP Status: 401 Unauthorized
    """

    def __init__(self, message: str = "Authentication failed", details: Optional[dict] = None):
        """
        Initialize authentication exception.

        Args:
            message: Description of authentication failure
            details: Additional context
        """
        super().__init__(
            message=message,
            error_code="AUTHENTICATION_FAILED",
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class AuthorizationException(AppException):
    """
    Authorization failure exception.

    Raised when user lacks permission to access a resource or
    perform an action.

    HTTP Status: 403 Forbidden
    """

    def __init__(self, message: str = "Access denied", details: Optional[dict] = None):
        """
        Initialize authorization exception.

        Args:
            message: Description of authorization failure
            details: Additional context (e.g., required permission)
        """
        super().__init__(
            message=message,
            error_code="AUTHORIZATION_FAILED",
            status_code=status.HTTP_403_FORBIDDEN,
            details=details,
        )


# ============================================================================
# Database Exceptions
# ============================================================================


class DatabaseException(AppException):
    """
    Database operation exception.

    Raised when database operations fail (e.g., connection error,
    constraint violation, transaction failure).

    HTTP Status: 500 Internal Server Error
    """

    def __init__(self, message: str, details: Optional[dict] = None):
        """
        Initialize database exception.

        Args:
            message: Description of database error
            details: Additional error context
        """
        super().__init__(
            message=message,
            error_code="DATABASE_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


# ============================================================================
# External Service Exceptions
# ============================================================================


class ExternalServiceException(AppException):
    """
    External service failure exception.

    Raised when external service calls fail (e.g., LLM API, storage service,
    embedding service).

    HTTP Status: 502 Bad Gateway
    """

    def __init__(self, service: str, message: str, details: Optional[dict] = None):
        """
        Initialize external service exception.

        Args:
            service: Name of the external service (e.g., "OpenAI", "MinIO")
            message: Description of the failure
            details: Additional context (e.g., error codes, retry info)
        """
        super().__init__(
            message=f"{service} service error: {message}",
            error_code="EXTERNAL_SERVICE_ERROR",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details=details or {"service": service},
        )


# ============================================================================
# Rate Limiting Exceptions
# ============================================================================


class RateLimitException(AppException):
    """
    Rate limit exceeded exception.

    Raised when user exceeds API rate limits.

    HTTP Status: 429 Too Many Requests
    """

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        retry_after: Optional[int] = None,
        details: Optional[dict] = None,
    ):
        """
        Initialize rate limit exception.

        Args:
            message: Description of rate limit
            retry_after: Seconds until rate limit resets
            details: Additional context
        """
        exception_details = details or {}
        if retry_after:
            exception_details["retry_after"] = retry_after

        super().__init__(
            message=message,
            error_code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details=exception_details,
        )


# ============================================================================
# Processing Exceptions
# ============================================================================


class ProcessingException(AppException):
    """
    Processing failure exception.

    Raised when document processing or background task execution fails.

    HTTP Status: 422 Unprocessable Entity
    """

    def __init__(self, message: str, details: Optional[dict] = None):
        """
        Initialize processing exception.

        Args:
            message: Description of processing failure
            details: Additional context (e.g., stage, error type)
        """
        super().__init__(
            message=message,
            error_code="PROCESSING_ERROR",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details,
        )


# ============================================================================
# Configuration Exceptions
# ============================================================================


class ConfigurationException(AppException):
    """
    Configuration error exception.

    Raised when application configuration is invalid or missing.

    HTTP Status: 500 Internal Server Error
    """

    def __init__(self, message: str, details: Optional[dict] = None):
        """
        Initialize configuration exception.

        Args:
            message: Description of configuration error
            details: Additional context
        """
        super().__init__(
            message=message,
            error_code="CONFIGURATION_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


# ============================================================================
# Storage Exceptions
# ============================================================================


class StorageError(AppException):
    """
    Storage operation exception.

    Raised when storage backend operations fail (e.g., upload, download,
    delete operations on MinIO, S3, or other storage backends).

    HTTP Status: 500 Internal Server Error
    """

    def __init__(self, message: str, details: Optional[dict] = None):
        """
        Initialize storage exception.

        Args:
            message: Description of storage error
            details: Additional error context
        """
        super().__init__(
            message=message,
            error_code="STORAGE_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


# ============================================================================
# Service Health Exceptions
# ============================================================================


class ServiceHealthException(AppException):
    """
    Service health check failure exception.

    Raised when a service health check fails (e.g., database connection,
    Redis connection, storage service).

    HTTP Status: 503 Service Unavailable
    """

    def __init__(
        self,
        service: str,
        message: str,
        details: Optional[dict] = None,
        is_critical: bool = True,
    ):
        """
        Initialize service health exception.

        Args:
            service: Name of the service (e.g., "Database", "Redis", "MinIO")
            message: Description of the health check failure
            details: Additional context (e.g., error message, connection info)
            is_critical: Whether this failure makes the service unavailable
        """
        exception_details = details or {}
        exception_details["service"] = service
        exception_details["is_critical"] = is_critical

        super().__init__(
            message=f"{service} health check failed: {message}",
            error_code="SERVICE_HEALTH_CHECK_FAILED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=exception_details,
        )


# ============================================================================
# Platform Integration Exceptions
# ============================================================================


class PlatformError(AppException):
    """
    Platform integration error exception.

    Raised when platform-specific operations fail (e.g., Telegram, WhatsApp
    integration errors).

    HTTP Status: 502 Bad Gateway
    """

    def __init__(self, platform: str, message: str, details: Optional[dict] = None):
        """
        Initialize platform error exception.

        Args:
            platform: Name of the platform (e.g., "Telegram", "WhatsApp")
            message: Description of the error
            details: Additional context
        """
        super().__init__(
            message=f"{platform} platform error: {message}",
            error_code="PLATFORM_ERROR",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details=details or {"platform": platform},
        )


# ============================================================================
# Exports
# ============================================================================

__all__ = [
    "AppException",
    "ValidationException",
    "ResourceNotFoundException",
    "ResourceAlreadyExistsException",
    "AuthenticationException",
    "AuthorizationException",
    "DatabaseException",
    "ExternalServiceException",
    "RateLimitException",
    "ProcessingException",
    "ConfigurationException",
    "StorageError",
    "ServiceHealthException",
    "PlatformError",
]
