"""
FastAPI application entry point.

Main application configuration, middleware setup, and router registration.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import close_db, init_db
from app.core.errors import AppException
from app.core.middleware import (
    APIKeyAuthMiddleware,
    ErrorHandlingMiddleware,
    LoggingMiddleware,
    RequestIDMiddleware,
)
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.rate_limit import limiter
from app.core.rate_limit_handler import rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Handles startup and shutdown events.
    """
    # Startup
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")
    logger.info(f"Debug mode: {settings.debug}")

    try:
        # Initialize database
        logger.info("Initializing database connection...")
        await init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        # Continue anyway - health check will show database as disconnected

    yield

    # Shutdown
    logger.info("Shutting down application...")
    try:
        await close_db()
        logger.info("Database connections closed")
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="""
# RAG Factory Template - Advanced RAG System with Multi-Agent Architecture

A production-ready, modular boilerplate for building document-based Retrieval-Augmented Generation (RAG) applications.

## Features

- **Multi-Project Support**: Isolated workspaces with project-based API keys
- **Flexible Authentication**: API key-based authentication (simple and secure)
- **Document Management**: Upload, process, and manage multiple document formats
- **Vector Search**: Semantic similarity search using pgvector
- **Flexible Storage**: Switch between MinIO (dev) and cloud S3 (production)
- **AI Generation**: Multi-agent system with Frontliner and Expert agents
- **Platform Integration**: Ready-to-use Telegram and WhatsApp adapters
- **Rate Limiting**: Configurable rate limiting per endpoint
- **Security**: Comprehensive security headers and audit logging
- **Async Processing**: Background document processing with Celery (database-backed, no Redis)

## Authentication

This API uses a two-tier authentication system:

### 🔑 Super Admin Key
- Used for administrative operations (creating projects)
- Stored in environment variable `SUPER_ADMIN_API_KEY`
- Full access to all projects and operations
- **Keep this secret!**

### 📱 Project API Keys
- Used for regular operations (upload documents, chat, etc.)
- Scoped to specific projects
- Generated when creating a project or via API
- Passed via `X-API-Key` header or `Authorization: Bearer <key>` header

### Getting Started

**For Administrators:**
1. Set `SUPER_ADMIN_API_KEY` in `.env` file
2. Create project: `POST /api/v1/projects` (with super admin key)
3. API returns project + first API key
4. Share project API key with client

**For Clients:**
1. Receive API key from administrator
2. Use in all requests: `X-API-Key: rag_...`
3. Access project resources (documents, chat, etc.)

## Rate Limits

- Document Upload: 10 requests/hour
- Search/Query: 20 requests/minute
- General API: 60 requests/minute

## Customization

This is a template - customize it for your specific use case:
- Add custom document extractors
- Implement custom embedding models
- Create custom retrieval strategies
- Add custom platform adapters
    """,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
    contact={
        "name": "RAG Factory",
        "url": "https://github.com/your-org/rag-factory-template",
    },
    license_info={
        "name": "MIT",
    },
    openapi_tags=[
        {
            "name": "projects",
            "description": "Project management and configuration",
        },
        {
            "name": "api-keys",
            "description": "API key generation and management",
        },
        {
            "name": "documents",
            "description": "Document upload, management, processing, and search operations",
        },
        {
            "name": "chat",
            "description": "RAG-powered chat and generation endpoints",
        },
        {
            "name": "conversations",
            "description": "Conversation history and management",
        },
        {
            "name": "webhooks",
            "description": "Platform webhook endpoints (Telegram, WhatsApp)",
        },
        {
            "name": "health",
            "description": "System health and status checks",
        },
    ],
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
    expose_headers=settings.cors_expose_headers,
    max_age=settings.cors_max_age,
)

# Add custom middleware (order matters!)
# Note: Middleware is executed in reverse order of addition
# So RequestIDMiddleware runs first, then Logging, then Auth, etc.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(ErrorHandlingMiddleware)
app.add_middleware(APIKeyAuthMiddleware)  # API key authentication
app.add_middleware(LoggingMiddleware)
app.add_middleware(RequestIDMiddleware)

# Add rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)


# ============================================================================
# Custom Exception Handlers
# ============================================================================


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    """
    Handle custom application exceptions.

    Provides consistent error response format for all AppException subclasses.

    Args:
        request: Incoming request
        exc: Application exception

    Returns:
        JSONResponse: Formatted error response
    """
    # Get request ID from request state
    request_id = getattr(request.state, "request_id", "N/A")

    # Log error with context
    logger.error(
        f"Application error: {exc.error_code} - {exc.message}",
        extra={
            "request_id": request_id,
            "error_code": exc.error_code,
            "status_code": exc.status_code,
            "path": request.url.path,
            "method": request.method,
            "details": exc.details,
        },
    )

    # Return formatted error response
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.error_code,
            "message": exc.message,
            "details": exc.details,
            "request_id": request_id,
        },
    )


# Include API routers
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["root"])
async def root():
    """
    Root endpoint.

    Returns:
        dict: Welcome message and API information
    """
    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.app_version,
        "docs": "/docs",
        "health": f"{settings.api_v1_prefix}/health",
    }


@app.exception_handler(404)
async def not_found_handler(request, exc):
    """
    Custom 404 handler.

    Args:
        request: Request object
        exc: Exception

    Returns:
        JSONResponse: 404 error response
    """
    return JSONResponse(
        status_code=404,
        content={
            "error": "Not Found",
            "message": f"The requested resource was not found: {request.url.path}",
            "suggestion": "Check the API documentation at /docs",
        },
    )


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    """
    Custom 500 handler.

    Args:
        request: Request object
        exc: Exception

    Returns:
        JSONResponse: 500 error response
    """
    logger.error(f"Internal server error: {exc}", exc_info=True)

    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "message": "An unexpected error occurred. Please try again later.",
            "request_id": getattr(request.state, "request_id", "N/A"),
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
