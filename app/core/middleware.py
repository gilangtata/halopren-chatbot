"""
Custom middleware for the FastAPI application.

Includes request ID tracking, logging, and error handling.
"""

import time
import uuid
from datetime import datetime, timezone
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

import logging

logger = logging.getLogger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add unique request ID to each request.

    Adds X-Request-ID header for request tracing.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and add request ID.

        Args:
            request: Incoming request
            call_next: Next middleware/endpoint

        Returns:
            Response: Response with request ID header
        """
        # Get or generate request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

        # Store request ID in request state
        request.state.request_id = request_id

        # Process request
        response = await call_next(request)

        # Add request ID to response headers
        response.headers["X-Request-ID"] = request_id

        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to log all requests and responses.

    Logs request method, path, status code, and duration.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and log details.

        Args:
            request: Incoming request
            call_next: Next middleware/endpoint

        Returns:
            Response: Response from endpoint
        """
        # Start timer
        start_time = time.time()

        # Get request ID if available
        request_id = getattr(request.state, "request_id", "N/A")

        # Log request
        logger.info(
            f"Request started: {request.method} {request.url.path} "
            f"[Request-ID: {request_id}]"
        )

        # Process request
        response = await call_next(request)

        # Calculate duration
        duration = time.time() - start_time

        # Log response
        logger.info(
            f"Request completed: {request.method} {request.url.path} "
            f"Status: {response.status_code} Duration: {duration:.3f}s "
            f"[Request-ID: {request_id}]"
        )

        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to catch and handle unhandled exceptions.

    Provides consistent error response format.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request with error handling.

        Args:
            request: Incoming request
            call_next: Next middleware/endpoint

        Returns:
            Response: Response or error response
        """
        try:
            response = await call_next(request)
            return response
        except Exception as exc:
            # Get request ID if available
            request_id = getattr(request.state, "request_id", "N/A")

            # Log error
            logger.error(
                f"Unhandled exception in {request.method} {request.url.path}: {exc} "
                f"[Request-ID: {request_id}]",
                exc_info=True,
            )

            # Return error response
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=500,
                content={
                    "error": "Internal server error",
                    "message": "An unexpected error occurred. Please try again later.",
                    "request_id": request_id,
                },
            )


# Export middleware classes
__all__ = [
    "RequestIDMiddleware",
    "LoggingMiddleware",
    "ErrorHandlingMiddleware",
]



class APIKeyAuthMiddleware(BaseHTTPMiddleware):
    """
    Middleware to authenticate requests using API keys.
    
    Extracts API key from X-API-Key or Authorization header,
    validates it against the database, and loads the associated
    project into request.state.
    
    The middleware can be bypassed in development mode by setting
    DISABLE_AUTH=true in environment variables.
    
    Authentication Flow:
        1. Extract API key from headers
        2. Check if auth is disabled (development mode)
        3. Lookup key_prefix in database (fast index lookup)
        4. Verify full key hash (bcrypt verification)
        5. Check expiration and is_active status
        6. Load associated project into request.state
        7. Update last_used_at timestamp (async)
    
    Protected Routes:
        - All routes under /api/v1/ except:
            - /api/v1/health (public)
            - /docs, /redoc, /openapi.json (documentation)
    
    Request State:
        - request.state.api_key: The validated APIKey model instance
        - request.state.project: The associated Project model instance
        - request.state.authenticated: Boolean indicating authentication status
    """
    
    # Routes that don't require authentication
    PUBLIC_ROUTES = {
        "/",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/api/v1/health",
    }
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request with API key authentication.
        
        Args:
            request: Incoming request
            call_next: Next middleware/endpoint
        
        Returns:
            Response: Response from endpoint or authentication error
        """
        from app.core.config import settings
        from app.core.database import AsyncSessionLocal
        from app.models.api_key import APIKey
        from app.models.project import Project
        from app.core.security import verify_api_key, extract_key_prefix
        from sqlalchemy import select
        from fastapi.responses import JSONResponse
        from datetime import datetime
        
        # Check if route is public
        if request.url.path in self.PUBLIC_ROUTES:
            return await call_next(request)
        
        # Check if authentication is disabled (development mode)
        if settings.disable_auth:
            logger.warning(
                "⚠️  Authentication is DISABLED - Development mode only! "
                "Set DISABLE_AUTH=false in production."
            )
            # Set authenticated flag but no actual API key
            request.state.authenticated = True
            request.state.api_key = None
            request.state.project = None
            request.state.is_super_admin = False
            return await call_next(request)
        
        # Extract API key from headers
        api_key = None

        # Try X-API-Key header first
        api_key = request.headers.get("X-API-Key")

        # Try Authorization header (Bearer token)
        if not api_key:
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                api_key = auth_header[7:]  # Remove "Bearer " prefix

        # Check if this is the super admin key
        if api_key and settings.super_admin_api_key and api_key == settings.super_admin_api_key:
            logger.info(
                f"Super admin authentication successful "
                f"[Request-ID: {getattr(request.state, 'request_id', 'N/A')}] Path: {request.url.path}"
            )
            # Set super admin flags
            request.state.authenticated = True
            request.state.is_super_admin = True
            request.state.api_key = None
            request.state.project = None
            return await call_next(request)

        # No API key provided
        if not api_key:
            request_id = getattr(request.state, "request_id", "N/A")
            logger.warning(
                f"Authentication failed: No API key provided "
                f"[Request-ID: {request_id}] Path: {request.url.path}"
            )
            return JSONResponse(
                status_code=401,
                content={
                    "error": "AUTH_ERROR",
                    "message": "API key required. Provide via X-API-Key header or Authorization: Bearer <key>",
                    "request_id": request_id,
                },
            )
        
        # Extract key prefix for fast lookup
        key_prefix = extract_key_prefix(api_key)
        
        # Validate API key against database
        async with AsyncSessionLocal() as session:
            try:
                # Fast lookup by prefix (indexed)
                result = await session.execute(
                    select(APIKey)
                    .where(APIKey.key_prefix == key_prefix)
                    .where(APIKey.is_active == True)
                )
                api_key_record = result.scalar_one_or_none()
                
                # Key not found or inactive
                if not api_key_record:
                    request_id = getattr(request.state, "request_id", "N/A")
                    logger.warning(
                        f"Authentication failed: Invalid API key prefix "
                        f"[Request-ID: {request_id}] Prefix: {key_prefix}"
                    )
                    return JSONResponse(
                        status_code=401,
                        content={
                            "error": "AUTH_ERROR",
                            "message": "Invalid API key",
                            "details": {"reason": "Key not found or inactive"},
                            "request_id": request_id,
                        },
                    )
                
                # Verify full key hash (bcrypt)
                if not verify_api_key(api_key, api_key_record.key_hash):
                    request_id = getattr(request.state, "request_id", "N/A")
                    logger.warning(
                        f"Authentication failed: Invalid API key hash "
                        f"[Request-ID: {request_id}] Prefix: {key_prefix}"
                    )
                    return JSONResponse(
                        status_code=401,
                        content={
                            "error": "AUTH_ERROR",
                            "message": "Invalid API key",
                            "details": {"reason": "Key verification failed"},
                            "request_id": request_id,
                        },
                    )
                
                # Check expiration
                if api_key_record.is_expired():
                    request_id = getattr(request.state, "request_id", "N/A")
                    logger.warning(
                        f"Authentication failed: API key expired "
                        f"[Request-ID: {request_id}] Key ID: {api_key_record.id}"
                    )
                    return JSONResponse(
                        status_code=401,
                        content={
                            "error": "AUTH_ERROR",
                            "message": "API key has expired",
                            "details": {
                                "expired_at": api_key_record.expires_at.isoformat() if api_key_record.expires_at else None
                            },
                            "request_id": request_id,
                        },
                    )
                
                # Load associated project
                result = await session.execute(
                    select(Project)
                    .where(Project.id == api_key_record.project_id)
                    .where(Project.is_active == True)
                )
                project = result.scalar_one_or_none()
                
                # Project not found or inactive
                if not project:
                    request_id = getattr(request.state, "request_id", "N/A")
                    logger.error(
                        f"Authentication failed: Project not found or inactive "
                        f"[Request-ID: {request_id}] Project ID: {api_key_record.project_id}"
                    )
                    return JSONResponse(
                        status_code=403,
                        content={
                            "error": "PROJECT_INACTIVE",
                            "message": "Associated project is not active",
                            "request_id": request_id,
                        },
                    )
                
                # Update last_used_at timestamp (async, don't wait)
                api_key_record.last_used_at = datetime.now(timezone.utc)
                await session.commit()
                
                # Store in request state
                request.state.authenticated = True
                request.state.is_super_admin = False
                request.state.api_key = api_key_record
                request.state.project = project
                
                # Log successful authentication
                logger.info(
                    f"Authentication successful: API Key ID {api_key_record.id} "
                    f"Project: {project.slug} [Request-ID: {getattr(request.state, 'request_id', 'N/A')}]"
                )
                
                # Continue to endpoint
                return await call_next(request)
                
            except Exception as e:
                request_id = getattr(request.state, "request_id", "N/A")
                logger.error(
                    f"Authentication error: {type(e).__name__}: {e} "
                    f"[Request-ID: {request_id}]",
                    exc_info=True,
                )
                return JSONResponse(
                    status_code=500,
                    content={
                        "error": "AUTH_ERROR",
                        "message": "Authentication service error",
                        "request_id": request_id,
                    },
                )


# Update exports
__all__ = [
    "RequestIDMiddleware",
    "LoggingMiddleware",
    "ErrorHandlingMiddleware",
    "APIKeyAuthMiddleware",
]
