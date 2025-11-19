"""
Health check endpoints (NO REDIS VERSION).

Provides comprehensive health checks for system components.
Redis health check removed for minimal system complexity.
"""

import logging
from asyncio import wait_for, TimeoutError as AsyncTimeoutError
from datetime import datetime
from typing import Dict, Any, Optional

from fastapi import APIRouter, status, Depends
from pydantic import BaseModel
from sqlalchemy import text, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import check_db_connection, get_async_session

# Configure logger
logger = logging.getLogger(__name__)

router = APIRouter()


class HealthStatus(BaseModel):
    """Health check response model."""

    status: str
    version: str
    services: Dict[str, Any]
    statistics: Optional[Dict[str, Any]] = None
    timestamp: str


class ServiceHealth(BaseModel):
    """Individual service health status."""

    name: str
    status: str
    message: str | None = None
    details: Optional[Dict[str, Any]] = None


class SystemMetrics(BaseModel):
    """System metrics response model."""

    database: Dict[str, Any]
    celery: Dict[str, Any]
    storage: Dict[str, Any]
    projects: Dict[str, Any]
    conversations: Dict[str, Any]
    timestamp: str


async def get_project_statistics(db: AsyncSession) -> Dict[str, Any]:
    """
    Get project statistics.
    
    Returns:
        Dict with project counts and statistics
    """
    try:
        from app.models.project import Project
        
        # Total projects
        total_result = await db.execute(
            text("SELECT COUNT(*) FROM projects")
        )
        total_projects = total_result.scalar()
        
        # Active projects
        active_result = await db.execute(
            text("SELECT COUNT(*) FROM projects WHERE is_active = true")
        )
        active_projects = active_result.scalar()
        
        return {
            "total": total_projects or 0,
            "active": active_projects or 0,
            "inactive": (total_projects or 0) - (active_projects or 0)
        }
    except Exception as e:
        logger.error(f"Failed to get project statistics: {e}")
        return {
            "total": 0,
            "active": 0,
            "inactive": 0,
            "error": str(e)
        }


async def get_conversation_statistics(db: AsyncSession) -> Dict[str, Any]:
    """
    Get conversation statistics.
    
    Returns:
        Dict with conversation counts and statistics
    """
    try:
        from app.models.conversation import Conversation

        # Total conversations
        total_result = await db.execute(
            text("SELECT COUNT(*) FROM conversations")
        )
        total_conversations = total_result.scalar()

        # Active conversations
        active_result = await db.execute(
            text("SELECT COUNT(*) FROM conversations WHERE is_active = true")
        )
        active_conversations = active_result.scalar()

        # Total turns (messages)
        turns_result = await db.execute(
            text("SELECT COUNT(*) FROM messages")
        )
        total_turns = turns_result.scalar()
        
        # Conversations by platform
        platform_result = await db.execute(
            text("""
                SELECT platform, COUNT(*) as count 
                FROM conversations 
                GROUP BY platform
            """)
        )
        by_platform = {row[0]: row[1] for row in platform_result.fetchall()}
        
        return {
            "total": total_conversations or 0,
            "active": active_conversations or 0,
            "total_turns": total_turns or 0,
            "by_platform": by_platform
        }
    except Exception as e:
        logger.error(f"Failed to get conversation statistics: {e}")
        return {
            "total": 0,
            "active": 0,
            "total_turns": 0,
            "by_platform": {},
            "error": str(e)
        }


async def check_platform_adapters() -> Dict[str, str]:
    """
    Check platform adapter availability.
    
    Returns:
        Dict with platform adapter statuses
    """
    try:
        from app.services.platforms.factory import PlatformAdapterFactory
        
        available_platforms = PlatformAdapterFactory.get_available_platforms()
        
        # Check each platform's configuration
        platform_status = {}
        for platform in available_platforms:
            # Check if platform is configured
            if platform == "telegram":
                has_config = hasattr(settings, "telegram_bot_token") and settings.telegram_bot_token
                platform_status[platform] = "configured" if has_config else "not_configured"
            elif platform == "whatsapp":
                has_config = hasattr(settings, "whatsapp_access_token") and settings.whatsapp_access_token
                platform_status[platform] = "configured" if has_config else "not_configured"
            else:
                platform_status[platform] = "available"
        
        return platform_status
    except Exception as e:
        logger.error(f"Failed to check platform adapters: {e}")
        return {"error": str(e)}


async def check_celery_health() -> Dict[str, Any]:
    """
    Check Celery worker health using Kombu-based monitoring.

    This function replaces the failing celery.control.inspect() approach
    with a reliable Kombu + database activity detection method that
    works with database-backed brokers.

    Returns:
        Dict with Celery status information
    """
    try:
        # Use Kombu-based worker monitor
        from app.services.kombu_worker_monitor import get_worker_monitor

        monitor = get_worker_monitor()
        worker_status = await monitor.get_worker_status()

        # Extract only the fields expected by the health check API
        return {
            "status": worker_status.get("status", "disconnected"),
            "workers": worker_status.get("workers", 0),
            "active_tasks": worker_status.get("active_tasks", 0),
            # Include additional info for debugging (optional)
            "connectivity": worker_status.get("connectivity", {}),
            "detection_methods": worker_status.get("detection_methods", {})
        }

    except Exception as e:
        logger.error(f"Failed to check Celery health with Kombu: {e}")
        return {
            "status": "error",
            "workers": 0,
            "active_tasks": 0,
            "error": str(e)
        }


async def check_storage_connection() -> bool:
    """
    Check storage backend connection health.

    Uses the configured storage backend (MinIO or S3) and calls its
    check_health() method. Uses timeout to prevent hanging.

    Returns:
        bool: True if storage backend is accessible, False otherwise
    """
    try:
        from app.services.storage import get_storage_backend

        # Get storage backend and check health with timeout
        storage = get_storage_backend()
        is_healthy = await wait_for(
            storage.check_health(),
            timeout=5.0,
        )
        return is_healthy
    except AsyncTimeoutError:
        logger.error(
            "Storage connection check failed: Timeout after 5 seconds",
            extra={
                "error_type": "timeout",
                "storage_backend": settings.storage_backend,
            },
        )
        return False
    except Exception as e:
        logger.error(
            f"Storage connection check failed: {type(e).__name__}: {e}",
            extra={
                "error_type": type(e).__name__,
                "error_message": str(e),
                "storage_backend": settings.storage_backend,
            },
            exc_info=True,
        )
        return False


async def check_llm_connection() -> bool:
    """
    Check LLM service connection health.

    Uses the configured LLM provider (Gemini, OpenAI, or Anthropic) and calls its
    check_health() method. Uses timeout to prevent hanging.

    Returns:
        bool: True if LLM service is accessible, False otherwise
    """
    try:
        from app.services.llm import get_llm_service

        # Get LLM service and check health with timeout
        llm_service = get_llm_service()
        is_healthy = await wait_for(
            llm_service.check_health(),
            timeout=10.0,  # LLM calls may take longer
        )
        return is_healthy
    except AsyncTimeoutError:
        logger.error(
            "LLM connection check failed: Timeout after 10 seconds",
            extra={
                "error_type": "timeout",
                "llm_provider": settings.llm_provider,
            },
        )
        return False
    except Exception as e:
        logger.error(
            f"LLM connection check failed: {type(e).__name__}: {e}",
            extra={
                "error_type": type(e).__name__,
                "error_message": str(e),
                "llm_provider": settings.llm_provider,
            },
            exc_info=True,
        )
        return False


@router.get("/health", response_model=HealthStatus)
async def health_check(db: AsyncSession = Depends(get_async_session)):
    """
    Comprehensive health check endpoint.

    Checks connectivity to:
    - PostgreSQL database
    - Storage backend (MinIO or S3, based on configuration)
    - LLM service (Gemini, OpenAI, or Anthropic, based on configuration)
    - Celery workers
    
    Also includes:
    - Project count and statistics
    - Conversation statistics
    - Platform adapter status

    Returns:
        - HTTP 200 OK: All services healthy
        - HTTP 503 Service Unavailable: One or more services degraded

    Example Response (Healthy):
        {
            "status": "healthy",
            "version": "1.0.0",
            "services": {
                "database": "connected",
                "storage": "connected",
                "llm": "connected",
                "celery": {
                    "status": "connected",
                    "workers": 2,
                    "active_tasks": 3
                },
                "platforms": {
                    "telegram": "configured",
                    "whatsapp": "not_configured"
                }
            },
            "statistics": {
                "projects": {
                    "total": 5,
                    "active": 4,
                    "inactive": 1
                },
                "conversations": {
                    "total": 150,
                    "active": 120,
                    "total_turns": 1500,
                    "by_platform": {
                        "telegram": 100,
                        "api": 50
                    }
                }
            },
            "timestamp": "2025-11-12T12:00:00Z"
        }
    """
    from fastapi.responses import JSONResponse

    # Check all services
    db_healthy = await check_db_connection()
    storage_healthy = await check_storage_connection()
    llm_healthy = await check_llm_connection()
    celery_health = await check_celery_health()
    
    # Get statistics (only if database is healthy)
    project_stats = None
    conversation_stats = None
    platform_status = None
    
    if db_healthy:
        project_stats = await get_project_statistics(db)
        conversation_stats = await get_conversation_statistics(db)
        platform_status = await check_platform_adapters()

    # Determine overall status
    celery_healthy = celery_health.get("status") in ["connected", "no_workers"]
    all_healthy = db_healthy and storage_healthy and llm_healthy and celery_healthy
    overall_status = "healthy" if all_healthy else "degraded"

    # Log degraded status
    if not all_healthy:
        logger.warning(
            f"System health degraded - Database: {db_healthy}, Storage: {storage_healthy}, "
            f"LLM: {llm_healthy}, Celery: {celery_healthy}",
            extra={
                "overall_status": overall_status,
                "services": {
                    "database": "connected" if db_healthy else "disconnected",
                    "storage": "connected" if storage_healthy else "disconnected",
                    "llm": "connected" if llm_healthy else "disconnected",
                    "celery": celery_health.get("status", "unknown"),
                },
            },
        )

    health_data = {
        "status": overall_status,
        "version": settings.app_version,
        "services": {
            "database": "connected" if db_healthy else "disconnected",
            "storage": "connected" if storage_healthy else "disconnected",
            "llm": "connected" if llm_healthy else "disconnected",
            "celery": celery_health,
            "platforms": platform_status or {}
        },
        "statistics": {
            "projects": project_stats,
            "conversations": conversation_stats
        } if db_healthy else None,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    # Return 503 for degraded, 200 for healthy
    status_code = status.HTTP_200_OK if all_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(status_code=status_code, content=health_data)


@router.get("/health/database", response_model=ServiceHealth)
async def database_health(db: AsyncSession = Depends(get_async_session)):
    """
    Check database health specifically with detailed pool information.

    Returns:
        - HTTP 200 OK: Database connected
        - HTTP 503 Service Unavailable: Database disconnected
    """
    from fastapi.responses import JSONResponse
    from app.core.database import async_engine

    db_healthy = await check_db_connection()
    
    # Get pool statistics
    pool_details = {}
    if db_healthy:
        try:
            pool = async_engine.pool
            pool_details = {
                "pool_size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "overflow": pool.overflow(),
                "max_overflow": settings.db_max_overflow,
                "total_connections": pool.size() + pool.overflow()
            }
        except Exception as e:
            logger.error(f"Failed to get pool statistics: {e}")
            pool_details = {"error": "Failed to retrieve pool statistics"}

    health_data = {
        "name": "database",
        "status": "connected" if db_healthy else "disconnected",
        "message": "PostgreSQL connection successful"
        if db_healthy
        else "Failed to connect to PostgreSQL",
        "details": pool_details if db_healthy else None
    }

    status_code = status.HTTP_200_OK if db_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(status_code=status_code, content=health_data)


@router.get("/health/storage", response_model=ServiceHealth)
async def storage_health():
    """
    Check storage backend health specifically with configuration details.

    Checks the configured storage backend (MinIO or S3).

    Returns:
        - HTTP 200 OK: Storage connected
        - HTTP 503 Service Unavailable: Storage disconnected
    """
    from fastapi.responses import JSONResponse

    storage_healthy = await check_storage_connection()
    
    # Get storage configuration details
    storage_details = {
        "backend": settings.storage_backend,
        "bucket": getattr(settings, f"{settings.storage_backend}_bucket", "unknown")
    }
    
    if settings.storage_backend == "minio":
        storage_details["endpoint"] = settings.minio_endpoint
    elif settings.storage_backend == "s3":
        storage_details["region"] = getattr(settings, "s3_region", "unknown")

    health_data = {
        "name": "storage",
        "status": "connected" if storage_healthy else "disconnected",
        "message": f"{settings.storage_backend.upper()} storage connection successful"
        if storage_healthy
        else f"Failed to connect to {settings.storage_backend.upper()} storage",
        "details": storage_details
    }

    status_code = status.HTTP_200_OK if storage_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(status_code=status_code, content=health_data)


@router.get("/health/llm", response_model=ServiceHealth)
async def llm_health():
    """
    Check LLM service health specifically with provider details.

    Checks the configured LLM provider (Gemini, OpenAI, or Anthropic).

    Returns:
        - HTTP 200 OK: LLM service connected
        - HTTP 503 Service Unavailable: LLM service disconnected
    """
    from fastapi.responses import JSONResponse

    llm_healthy = await check_llm_connection()
    
    # Get LLM configuration details
    llm_details = {
        "provider": settings.llm_provider,
        "model": settings.llm_model
    }

    health_data = {
        "name": "llm",
        "status": "connected" if llm_healthy else "disconnected",
        "message": f"{settings.llm_provider.upper()} LLM service connection successful"
        if llm_healthy
        else f"Failed to connect to {settings.llm_provider.upper()} LLM service",
        "details": llm_details
    }

    status_code = status.HTTP_200_OK if llm_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(status_code=status_code, content=health_data)


@router.get("/health/celery", response_model=ServiceHealth)
async def celery_health():
    """
    Check Celery worker health specifically.

    Checks Celery worker connectivity and provides worker statistics.

    Returns:
        - HTTP 200 OK: Celery workers connected
        - HTTP 503 Service Unavailable: No workers or connection failed
    """
    from fastapi.responses import JSONResponse

    celery_health_data = await check_celery_health()
    
    celery_healthy = celery_health_data.get("status") in ["connected", "no_workers"]
    
    health_data = {
        "name": "celery",
        "status": celery_health_data.get("status", "unknown"),
        "message": f"Celery workers: {celery_health_data.get('workers', 0)}, "
                   f"Active tasks: {celery_health_data.get('active_tasks', 0)}"
        if celery_healthy
        else f"Failed to connect to Celery: {celery_health_data.get('error', 'Unknown error')}",
        "details": celery_health_data
    }

    status_code = status.HTTP_200_OK if celery_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(status_code=status_code, content=health_data)


async def get_storage_metrics() -> Dict[str, Any]:
    """
    Get storage usage metrics.
    
    Returns:
        Dict with storage metrics
    """
    try:
        from app.services.storage import get_storage_backend
        
        storage = get_storage_backend()
        
        # Basic storage info
        metrics = {
            "backend": settings.storage_backend,
            "bucket": getattr(settings, f"{settings.storage_backend}_bucket", "unknown"),
            "status": "connected" if await storage.check_health() else "disconnected"
        }
        
        # Note: Actual storage usage would require backend-specific implementation
        # This is a placeholder for future enhancement
        
        return metrics
    except Exception as e:
        logger.error(f"Failed to get storage metrics: {e}")
        return {
            "backend": settings.storage_backend,
            "status": "error",
            "error": str(e)
        }


async def get_celery_queue_metrics() -> Dict[str, Any]:
    """
    Get Celery queue metrics.
    
    Returns:
        Dict with queue length and task statistics
    """
    try:
        from app.celery_app import app as celery_app
        
        # Inspect Celery
        inspect = celery_app.control.inspect(timeout=3.0)
        
        # Get reserved tasks (queued)
        reserved = inspect.reserved()
        active = inspect.active()
        scheduled = inspect.scheduled()
        
        if reserved is None:
            return {
                "status": "disconnected",
                "queue_length": 0,
                "active_tasks": 0,
                "scheduled_tasks": 0
            }
        
        # Calculate totals
        total_reserved = sum(len(tasks) for tasks in reserved.values()) if reserved else 0
        total_active = sum(len(tasks) for tasks in active.values()) if active else 0
        total_scheduled = sum(len(tasks) for tasks in scheduled.values()) if scheduled else 0
        
        return {
            "status": "connected",
            "queue_length": total_reserved,
            "active_tasks": total_active,
            "scheduled_tasks": total_scheduled,
            "total_pending": total_reserved + total_active + total_scheduled
        }
    except Exception as e:
        logger.error(f"Failed to get Celery queue metrics: {e}")
        return {
            "status": "error",
            "queue_length": 0,
            "active_tasks": 0,
            "scheduled_tasks": 0,
            "error": str(e)
        }


@router.get("/metrics", response_model=SystemMetrics)
async def system_metrics(db: AsyncSession = Depends(get_async_session)):
    """
    Get comprehensive system metrics.
    
    Provides detailed metrics about:
    - Database connection pool status
    - Celery queue length and task statistics
    - Storage usage
    - Project counts
    - Conversation statistics
    
    Returns:
        SystemMetrics with all system metrics
        
    Example Response:
        {
            "database": {
                "pool_size": 10,
                "checked_in": 7,
                "checked_out": 3,
                "overflow": 0,
                "max_overflow": 20,
                "total_connections": 10
            },
            "celery": {
                "status": "connected",
                "queue_length": 5,
                "active_tasks": 3,
                "scheduled_tasks": 2,
                "total_pending": 10
            },
            "storage": {
                "backend": "minio",
                "bucket": "documents",
                "status": "connected"
            },
            "projects": {
                "total": 5,
                "active": 4,
                "inactive": 1
            },
            "conversations": {
                "total": 150,
                "active": 120,
                "total_turns": 1500,
                "by_platform": {
                    "telegram": 100,
                    "api": 50
                }
            },
            "timestamp": "2025-11-12T12:00:00Z"
        }
    """
    from app.core.database import async_engine
    
    # Get database pool metrics
    database_metrics = {}
    try:
        pool = async_engine.pool
        database_metrics = {
            "pool_size": pool.size(),
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "overflow": pool.overflow(),
            "max_overflow": settings.db_max_overflow,
            "total_connections": pool.size() + pool.overflow(),
            "status": "connected" if await check_db_connection() else "disconnected"
        }
    except Exception as e:
        logger.error(f"Failed to get database metrics: {e}")
        database_metrics = {
            "status": "error",
            "error": str(e)
        }
    
    # Get Celery metrics
    celery_metrics = await get_celery_queue_metrics()
    
    # Get storage metrics
    storage_metrics = await get_storage_metrics()
    
    # Get project statistics
    project_stats = await get_project_statistics(db)
    
    # Get conversation statistics
    conversation_stats = await get_conversation_statistics(db)
    
    metrics_data = {
        "database": database_metrics,
        "celery": celery_metrics,
        "storage": storage_metrics,
        "projects": project_stats,
        "conversations": conversation_stats,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    
    return metrics_data


# Export router
__all__ = ["router"]



# ============================================================================
# Rate Limit Statistics Endpoint
# ============================================================================

@router.get("/rate-limit-stats")
async def rate_limit_statistics():
    """
    Get rate limit violation statistics.
    
    Returns aggregated statistics about rate limit violations including:
    - Total violations across all identifiers
    - Top violators (API keys or IPs)
    - Recent violation details
    
    This endpoint is useful for:
    - Monitoring API usage patterns
    - Identifying abusive clients
    - Adjusting rate limits based on actual usage
    - Debugging rate limit issues
    
    Returns:
        Dict: Rate limit statistics
    
    Example Response:
        {
            "total_violations": 150,
            "unique_identifiers": 12,
            "top_violators": [
                {
                    "identifier": "api_key:123",
                    "violation_count": 45,
                    "last_violation": "2025-11-12T10:30:00Z"
                }
            ],
            "generated_at": "2025-11-12T10:35:00Z"
        }
    """
    from app.core.rate_limit_handler import get_all_rate_limit_stats
    
    stats = get_all_rate_limit_stats()
    
    logger.info(
        f"Rate limit statistics requested: "
        f"{stats['total_violations']} total violations, "
        f"{stats['unique_identifiers']} unique identifiers"
    )
    
    return stats


@router.get("/rate-limit-stats/{identifier}")
async def rate_limit_statistics_by_identifier(identifier: str):
    """
    Get rate limit violation statistics for a specific identifier.
    
    Args:
        identifier: Rate limit identifier (e.g., "api_key:123" or IP address)
    
    Returns:
        Dict: Statistics for the specified identifier
    
    Example Response:
        {
            "identifier": "api_key:123",
            "total_violations": 45,
            "recent_violations": [
                {
                    "timestamp": "2025-11-12T10:30:00Z",
                    "endpoint": "POST /api/v1/projects/1/chat",
                    "limit": "20 per minute"
                }
            ]
        }
    """
    from app.core.rate_limit_handler import get_rate_limit_stats
    
    stats = get_rate_limit_stats(identifier)
    
    logger.info(
        f"Rate limit statistics requested for {identifier}: "
        f"{stats['total_violations']} violations"
    )
    
    return stats
