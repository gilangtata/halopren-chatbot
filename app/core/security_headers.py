"""
Security Headers Middleware

Adds comprehensive security headers to all HTTP responses.

Implements:
- Content Security Policy (CSP)
- HTTP Strict Transport Security (HSTS)
- X-Frame-Options
- X-Content-Type-Options
- X-XSS-Protection
- Referrer-Policy
- Permissions-Policy

Requirements: 15.3, 15.4
"""

import logging
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add security headers to all responses.
    
    Security headers help protect against common web vulnerabilities:
    - XSS (Cross-Site Scripting)
    - Clickjacking
    - MIME type sniffing
    - Information disclosure
    - Man-in-the-middle attacks
    
    Can be enabled/disabled via ENABLE_SECURITY_HEADERS environment variable.
    """
    
    def __init__(self, app: ASGIApp):
        """
        Initialize security headers middleware.
        
        Args:
            app: ASGI application
        """
        super().__init__(app)
        self.enabled = settings.enable_security_headers
        
        if not self.enabled:
            logger.warning(
                "⚠️  Security headers are DISABLED. "
                "Set ENABLE_SECURITY_HEADERS=true in production."
            )
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and add security headers to response.
        
        Args:
            request: Incoming request
            call_next: Next middleware/endpoint
        
        Returns:
            Response: Response with security headers
        """
        # Process request
        response = await call_next(request)
        
        # Skip adding headers if disabled
        if not self.enabled:
            return response
        
        # Add security headers
        self._add_security_headers(response, request)
        
        return response
    
    def _add_security_headers(self, response: Response, request: Request) -> None:
        """
        Add security headers to response.

        Args:
            response: Response object
            request: Request object
        """
        # Check if the request is for documentation endpoints
        is_docs_request = request.url.path in ["/docs", "/redoc", "/openapi.json"]

        # Content Security Policy (CSP)
        # Restricts sources of content that can be loaded
        # Note: This is a restrictive policy - adjust based on your needs
        csp_directives = [
            "default-src 'self'",  # Only allow resources from same origin
        ]

        # More permissive CSP for documentation endpoints to allow external CDN resources
        if is_docs_request:
            csp_directives.extend([
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net",  # Allow Swagger UI CDN
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net",  # Allow Swagger UI CDN styles
                "img-src 'self' data: https: https://cdn.jsdelivr.net",  # Allow images from same origin, data URIs, HTTPS, and Swagger UI CDN
                "font-src 'self' data: https://cdn.jsdelivr.net",  # Allow fonts from same origin, data URIs, and Swagger UI CDN
                "connect-src 'self' https://cdn.jsdelivr.net",  # Allow connections to Swagger UI CDN
            ])
        else:
            # Stricter CSP for API endpoints
            csp_directives.extend([
                "script-src 'self' 'unsafe-inline' 'unsafe-eval'",  # Allow inline scripts (needed for some API functionality)
                "style-src 'self' 'unsafe-inline'",  # Allow inline styles (needed for some API functionality)
                "img-src 'self' data: https:",  # Allow images from same origin, data URIs, and HTTPS
                "font-src 'self' data:",  # Allow fonts from same origin and data URIs
                "connect-src 'self'",  # Allow AJAX/WebSocket to same origin
            ])

        # Common directives for all endpoints
        csp_directives.extend([
            "frame-ancestors 'none'",  # Prevent embedding in iframes (clickjacking protection)
            "base-uri 'self'",  # Restrict base tag URLs
            "form-action 'self'",  # Restrict form submission targets
        ])

        response.headers["Content-Security-Policy"] = "; ".join(csp_directives)
        
        # HTTP Strict Transport Security (HSTS)
        # Forces HTTPS connections for 1 year
        # Only add if request is HTTPS (or behind HTTPS proxy)
        if request.url.scheme == "https" or request.headers.get("X-Forwarded-Proto") == "https":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains; preload"
            )
        
        # X-Frame-Options
        # Prevents clickjacking by disallowing embedding in iframes
        response.headers["X-Frame-Options"] = "DENY"
        
        # X-Content-Type-Options
        # Prevents MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"
        
        # X-XSS-Protection
        # Enables browser's XSS filter (legacy, but still useful)
        response.headers["X-XSS-Protection"] = "1; mode=block"
        
        # Referrer-Policy
        # Controls how much referrer information is sent
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        
        # Permissions-Policy (formerly Feature-Policy)
        # Restricts browser features and APIs
        permissions_directives = [
            "geolocation=()",  # Disable geolocation
            "microphone=()",  # Disable microphone
            "camera=()",  # Disable camera
            "payment=()",  # Disable payment API
            "usb=()",  # Disable USB API
            "magnetometer=()",  # Disable magnetometer
            "gyroscope=()",  # Disable gyroscope
            "accelerometer=()",  # Disable accelerometer
        ]
        response.headers["Permissions-Policy"] = ", ".join(permissions_directives)
        
        # X-Permitted-Cross-Domain-Policies
        # Restricts Adobe Flash and PDF cross-domain requests
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        
        # Cache-Control for sensitive endpoints
        # Prevent caching of API responses
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        
        # Server header removal (hide server information)
        # Note: This might be overridden by the web server (nginx, etc.)
        if "Server" in response.headers:
            del response.headers["Server"]
        
        # Add custom security header for API version
        response.headers["X-API-Version"] = settings.app_version
        
        # Log security headers addition (debug only)
        if settings.debug:
            logger.debug(
                f"Security headers added to {request.method} {request.url.path}"
            )


# Export middleware
__all__ = ["SecurityHeadersMiddleware"]
