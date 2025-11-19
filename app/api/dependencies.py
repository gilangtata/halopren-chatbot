"""
FastAPI dependency injection for authentication and database sessions.

Provides reusable dependencies for route handlers.
Uses API key-based authentication (no user model).
"""

import os
from typing import Annotated, Optional, TYPE_CHECKING

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.errors import AuthenticationException
from app.repositories.document_repository import DocumentRepository

if TYPE_CHECKING:
    from app.models.project import Project


async def get_document_repository(
    db: Annotated[AsyncSession, Depends(get_async_session)]
) -> DocumentRepository:
    """
    Get DocumentRepository instance with database session.

    Args:
        db: Database session

    Returns:
        DocumentRepository: Repository instance
    """
    return DocumentRepository(db)


async def get_current_project(request: Request) -> Optional["Project"]:
    """
    Get current project from request state (set by API key middleware).

    Args:
        request: FastAPI request object

    Returns:
        Optional[Project]: Current project if authenticated with API key, None otherwise
    """
    return getattr(request.state, "project", None)


async def require_project(project: Annotated[Optional["Project"], Depends(get_current_project)]) -> "Project":
    """
    Require a project to be present (enforces API key authentication).

    Args:
        project: Current project from request state

    Returns:
        Project: Current project

    Raises:
        AuthenticationException: If no project is present (no valid API key)
    """
    if project is None:
        raise AuthenticationException(
            message="Project authentication required",
            details={"hint": "Provide a valid API key via X-API-Key header"}
        )
    return project


def is_super_admin(request: Request) -> bool:
    """
    Check if the current request is from a super admin.

    Args:
        request: FastAPI request object

    Returns:
        bool: True if super admin, False otherwise
    """
    return getattr(request.state, "is_super_admin", False)


async def require_super_admin(request: Request) -> bool:
    """
    Require super admin authentication.

    Args:
        request: FastAPI request object

    Returns:
        bool: True if super admin

    Raises:
        AuthenticationException: If not super admin
    """
    if not is_super_admin(request):
        raise AuthenticationException(
            message="Super admin authentication required",
            details={"hint": "Provide the super admin API key via X-API-Key header"}
        )
    return True


async def require_super_admin_or_project(
    request: Request,
    project: Annotated[Optional["Project"], Depends(get_current_project)]
) -> tuple[bool, Optional["Project"]]:
    """
    Require either super admin OR project authentication.

    Args:
        request: FastAPI request object
        project: Current project from request state

    Returns:
        tuple: (is_super_admin, project)

    Raises:
        AuthenticationException: If neither super admin nor project auth
    """
    is_admin = is_super_admin(request)

    if not is_admin and project is None:
        raise AuthenticationException(
            message="Authentication required",
            details={"hint": "Provide either super admin key or project API key"}
        )

    return (is_admin, project)


# Type aliases for cleaner dependency injection
CurrentProject = Annotated[Optional["Project"], Depends(get_current_project)]
RequiredProject = Annotated["Project", Depends(require_project)]
RequireSuperAdmin = Annotated[bool, Depends(require_super_admin)]
SuperAdminOrProject = Annotated[tuple[bool, Optional["Project"]], Depends(require_super_admin_or_project)]
DatabaseSession = Annotated[AsyncSession, Depends(get_async_session)]
DocumentRepo = Annotated[DocumentRepository, Depends(get_document_repository)]
