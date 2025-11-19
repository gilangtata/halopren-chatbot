"""
Rate Limit Exception Handler

Custom handler for rate limit violations with logging and tracking.

Features:
- Detailed logging of rate limit violations
- Per-API-key usage tracking
- Violation statistics
- Custom error responses

Requirements: 15.5
"""

import logging
from datetime import datetime
from typing import Dict, Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

logger = logging.getLogger(__name__)


# In-memory storage for rate limit violations (for simple tracking)
# In production, consider using Redis or database for persistence
rate_limit_violations: Dict[str, list] = {}


def log_rate_limit_violation(
    request: Request,
    identifier: str,
    limit: str,
    endpoint: str
) -> None:
    """
    Log rate limit violation with detailed information.
    
    Args:
        request: FastAPI request
        identifier: Rate limit identifier (API key or IP)
        limit: Rate limit that was exceeded
        endpoint: Endpoint that was rate limited
    """
    # Extract additional context
    api_key_id = None
    api_key_name = None
    project_id = None
    project_slug = None
    
    if hasattr(request.state, "api_key") and request.state.api_key:
        api_key_id = request.state.api_key.id
        api_key_name = request.state.api_key.name
    
    if hasattr(request.state, "project") and request.state.project:
        project_id = request.state.project.id
        project_slug = request.state.project.slug
    
    # Get request ID for tracing
    request_id = getattr(request.state, "request_id", "N/A")
    
    # Log violation with full context
    logger.warning(
        f"⚠️  RATE LIMIT EXCEEDED: {identifier} - {limit} - {endpoint}",
        extra={
            "event": "rate_limit_exceeded",
            "identifier": identifier,
            "limit": limit,
            "endpoint": endpoint,
            "method": request.method,
            "path": request.url.path,
            "api_key_id": api_key_id,
            "api_key_name": api_key_name,
            "project_id": project_id,
            "project_slug": project_slug,
            "request_id": request_id,
            "timestamp": datetime.utcnow().isoformat(),
            "user_agent": request.headers.get("User-Agent"),
            "ip_address": request.client.host if request.client else None,
        }
    )
    
    # Track violation in memory (for statistics)
    if identifier not in rate_limit_violations:
        rate_limit_violations[identifier] = []
    
    rate_limit_violations[identifier].append({
        "timestamp": datetime.utcnow(),
        "endpoint": endpoint,
        "limit": limit,
        "api_key_id": api_key_id,
        "project_id": project_id,
    })
    
    # Keep only last 100 violations per identifier
    if len(rate_limit_violations[identifier]) > 100:
        rate_limit_violations[identifier] = rate_limit_violations[identifier][-100:]


def get_rate_limit_stats(identifier: str) -> Dict[str, Any]:
    """
    Get rate limit violation statistics for an identifier.
    
    Args:
        identifier: Rate limit identifier (API key or IP)
    
    Returns:
        Dict: Statistics including violation count and recent violations
    """
    violations = rate_limit_violations.get(identifier, [])
    
    return {
        "identifier": identifier,
        "total_violations": len(violations),
        "recent_violations": [
            {
                "timestamp": v["timestamp"].isoformat(),
                "endpoint": v["endpoint"],
                "limit": v["limit"],
            }
            for v in violations[-10:]  # Last 10 violations
        ]
    }


def get_all_rate_limit_stats() -> Dict[str, Any]:
    """
    Get rate limit violation statistics for all identifiers.
    
    Returns:
        Dict: Aggregated statistics
    """
    total_violations = sum(len(v) for v in rate_limit_violations.values())
    
    # Get top violators
    top_violators = sorted(
        [
            {
                "identifier": identifier,
                "violation_count": len(violations),
                "last_violation": violations[-1]["timestamp"].isoformat() if violations else None,
            }
            for identifier, violations in rate_limit_violations.items()
        ],
        key=lambda x: x["violation_count"],
        reverse=True
    )[:10]  # Top 10 violators
    
    return {
        "total_violations": total_violations,
        "unique_identifiers": len(rate_limit_violations),
        "top_violators": top_violators,
        "generated_at": datetime.utcnow().isoformat(),
    }


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    """
    Custom handler for rate limit exceeded exceptions.
    
    Provides detailed error response and logs violation.
    
    Args:
        request: FastAPI request
        exc: RateLimitExceeded exception
    
    Returns:
        JSONResponse: Error response with rate limit information
    """
    # Extract rate limit information from exception
    # The exception message format is: "Rate limit exceeded: X per Y"
    limit_info = str(exc).replace("Rate limit exceeded: ", "")
    
    # Get identifier
    from app.core.rate_limit import get_api_key_identifier
    identifier = get_api_key_identifier(request)
    
    # Log violation
    log_rate_limit_violation(
        request=request,
        identifier=identifier,
        limit=limit_info,
        endpoint=f"{request.method} {request.url.path}"
    )
    
    # Get request ID
    request_id = getattr(request.state, "request_id", "N/A")
    
    # Build error response
    error_response = {
        "error": "RATE_LIMIT_EXCEEDED",
        "message": f"Rate limit exceeded: {limit_info}",
        "details": {
            "limit": limit_info,
            "endpoint": request.url.path,
            "retry_after": "Please wait before making more requests",
        },
        "request_id": request_id,
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    # Add API key information if authenticated
    if hasattr(request.state, "api_key") and request.state.api_key:
        error_response["details"]["api_key_id"] = request.state.api_key.id
        error_response["details"]["api_key_name"] = request.state.api_key.name
    
    # Return 429 Too Many Requests
    return JSONResponse(
        status_code=429,
        content=error_response,
        headers={
            "Retry-After": "60",  # Suggest retry after 60 seconds
            "X-RateLimit-Limit": limit_info,
        }
    )


# Export functions
__all__ = [
    "rate_limit_exceeded_handler",
    "log_rate_limit_violation",
    "get_rate_limit_stats",
    "get_all_rate_limit_stats",
]
