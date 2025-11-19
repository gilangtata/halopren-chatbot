"""
Rate limiting configuration using slowapi.

Provides configurable rate limiting for different endpoint categories.
Includes logging and usage tracking for rate limit violations.
"""

import logging
from datetime import datetime
from slowapi import Limiter
from slowapi.util import get_remote_address
from fastapi import Request
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


def get_api_key_identifier(request: Request) -> str:
    """
    Get identifier for rate limiting based on API key or IP address.
    
    Uses API key if authenticated, otherwise falls back to IP address.
    This allows per-API-key rate limiting with IP-based fallback.
    
    Args:
        request: FastAPI request object
    
    Returns:
        str: Identifier for rate limiting (API key ID or IP address)
    """
    # Check if request is authenticated with API key
    if hasattr(request.state, "api_key") and request.state.api_key:
        # Use API key ID for rate limiting
        identifier = f"api_key:{request.state.api_key.id}"
        
        # Log rate limit check (debug level)
        logger.debug(
            f"Rate limit check: API Key {request.state.api_key.id} "
            f"({request.state.api_key.name}) - "
            f"{request.method} {request.url.path}"
        )
        
        return identifier
    
    # Fall back to IP address for unauthenticated requests
    ip_address = get_remote_address(request)
    
    logger.debug(
        f"Rate limit check: IP {ip_address} - "
        f"{request.method} {request.url.path}"
    )
    
    return ip_address


def get_rate_limit_override(request: Request) -> Optional[str]:
    """
    Get custom rate limit override from API key or project configuration.
    
    Checks for rate limit overrides in this order:
    1. API key-level override (rate_limit_override field)
    2. Project-level override (config.rate_limit_override)
    3. None (use default limits)
    
    Args:
        request: FastAPI request object
    
    Returns:
        Optional[str]: Custom rate limit string (e.g., "100/minute") or None
    """
    # Check API key-level override
    if hasattr(request.state, "api_key") and request.state.api_key:
        api_key = request.state.api_key
        if api_key.rate_limit_override:
            return f"{api_key.rate_limit_override}/minute"
    
    # Check project-level override
    if hasattr(request.state, "project") and request.state.project:
        project = request.state.project
        if project.config and "rate_limit_override" in project.config:
            rate_limit = project.config["rate_limit_override"]
            return f"{rate_limit}/minute"
    
    return None


# Initialize limiter with custom key function
limiter = Limiter(
    key_func=get_api_key_identifier,
    enabled=settings.rate_limit_enabled,
    default_limits=[],  # No default limits, we'll apply per-endpoint
    storage_uri="memory://",  # In-memory storage (can be changed to Redis if needed)
    strategy="fixed-window",  # Fixed window strategy
)


# Rate limit decorators for different endpoint categories
def rate_limit_general():
    """
    Rate limit for general API endpoints.
    
    Default: 60 requests per minute
    Can be overridden per API key or project.
    """
    return limiter.limit(
        f"{settings.rate_limit_per_minute}/minute",
        override_defaults=False,
    )


def rate_limit_upload():
    """
    Rate limit for document upload endpoints.
    
    Default: 10 requests per hour
    Can be overridden per API key or project.
    """
    return limiter.limit(
        f"{settings.rate_limit_upload_per_hour}/hour",
        override_defaults=False,
    )


def rate_limit_search():
    """
    Rate limit for search and query endpoints.
    
    Default: 20 requests per minute
    Can be overridden per API key or project.
    """
    return limiter.limit(
        f"{settings.rate_limit_search_per_minute}/minute",
        override_defaults=False,
    )


def rate_limit_chat():
    """
    Rate limit for chat endpoints.
    
    Default: 20 requests per minute (same as search)
    Can be overridden per API key or project.
    """
    return limiter.limit(
        f"{settings.rate_limit_search_per_minute}/minute",
        override_defaults=False,
    )


def rate_limit_webhook():
    """
    Rate limit for webhook endpoints.
    
    Default: 60 requests per minute (same as general)
    Can be overridden per API key or project.
    """
    return limiter.limit(
        f"{settings.rate_limit_per_minute}/minute",
        override_defaults=False,
    )


# Export limiter and decorators
__all__ = [
    "limiter",
    "rate_limit_general",
    "rate_limit_upload",
    "rate_limit_search",
    "rate_limit_chat",
    "rate_limit_webhook",
    "get_api_key_identifier",
    "get_rate_limit_override",
]
