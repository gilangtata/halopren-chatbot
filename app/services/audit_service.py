"""
Audit logging service for security and compliance.

Logs all important user actions and API requests.
"""

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)


class AuditService:
    """Service for audit logging."""

    def __init__(self, db: AsyncSession):
        """
        Initialize audit service.

        Args:
            db: Database session
        """
        self.db = db

    async def log_action(
        self,
        action: str,
        user_id: Optional[int] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
        status: str = "success",
        error_message: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> AuditLog:
        """
        Log an audit action.

        Args:
            action: Action performed (e.g., "login", "upload_document", "delete_document")
            user_id: User ID performing action
            resource_type: Type of resource affected (e.g., "document", "user")
            resource_id: ID of affected resource
            details: Additional details as JSON
            status: Status of action ("success" or "failed")
            error_message: Error message if action failed
            ip_address: IP address of requester
            user_agent: User agent string
            request_id: Unique request ID

        Returns:
            AuditLog: Created audit log entry
        """
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            status=status,
            error_message=error_message,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            created_at=datetime.utcnow(),
        )

        self.db.add(audit_log)
        await self.db.flush()

        logger.info(
            f"Audit: {action} by user {user_id} on {resource_type}:{resource_id} - {status}",
            extra={
                "audit_id": audit_log.id,
                "user_id": user_id,
                "action": action,
                "status": status,
            },
        )

        return audit_log

    async def log_from_request(
        self,
        request: Request,
        action: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> AuditLog:
        """
        Log action from FastAPI request context.

        Args:
            request: FastAPI request
            action: Action performed
            resource_type: Type of resource
            resource_id: Resource ID
            details: Additional details
            status: Action status
            error_message: Error message

        Returns:
            AuditLog: Created audit log entry
        """
        # Extract user ID from request state (set by auth dependency)
        user_id = None
        if hasattr(request.state, "user") and request.state.user:
            user_id = request.state.user.id

        # Get client IP
        ip_address = request.client.host if request.client else None

        # Get user agent
        user_agent = request.headers.get("user-agent")

        # Get request ID
        request_id = getattr(request.state, "request_id", None)

        return await self.log_action(
            action=action,
            user_id=user_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            status=status,
            error_message=error_message,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
        )


async def get_audit_service(db: AsyncSession) -> AuditService:
    """
    Get audit service instance.

    Args:
        db: Database session

    Returns:
        AuditService: Audit service instance
    """
    return AuditService(db)
