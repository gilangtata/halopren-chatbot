"""
API key management endpoints.

Provides endpoints for creating, listing, updating, and revoking API keys.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import is_super_admin
from app.core.database import get_async_session
from app.core.security import generate_api_key
from app.models.api_key import APIKey
from app.models.project import Project
from app.repositories.api_key_repository import APIKeyRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.api_key import (
    APIKeyCreate,
    APIKeyCreateResponse,
    APIKeyListResponse,
    APIKeyResponse,
    APIKeyUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/projects/{project_id}/api-keys", tags=["api-keys"])


# ============================================================================
# Dependencies
# ============================================================================


async def get_project_or_404(
    project_id: Annotated[int, Path(description="Project ID")],
    request: Request,
    session: AsyncSession = Depends(get_async_session),
) -> Project:
    """
    Get project by ID or raise 404.

    Super admin can access any project.
    Regular users can only access their own project.

    Args:
        project_id: Project ID from path
        request: FastAPI request object
        session: Database session

    Returns:
        Project: The project

    Raises:
        HTTPException: 404 if project not found or inactive
        HTTPException: 403 if not authorized to access project
    """
    repo = ProjectRepository(session)
    project = await repo.get_by_id(project_id)

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "PROJECT_NOT_FOUND",
                "message": f"Project with ID {project_id} not found",
            },
        )

    # Super admin can access any project
    if is_super_admin(request):
        return project

    # Regular user: check if project matches their authenticated project
    current_project = getattr(request.state, "project", None)
    if not current_project or current_project.id != project_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "PROJECT_ACCESS_DENIED",
                "message": f"You don't have access to project {project_id}",
            },
        )

    if not project.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "PROJECT_INACTIVE",
                "message": f"Project {project.slug} is not active",
            },
        )

    return project


async def get_api_key_or_404(
    project_id: Annotated[int, Path(description="Project ID")],
    key_id: Annotated[int, Path(description="API key ID")],
    session: AsyncSession = Depends(get_async_session),
) -> APIKey:
    """
    Get API key by ID or raise 404.
    
    Validates that the key belongs to the specified project.
    
    Args:
        project_id: Project ID from path
        key_id: API key ID from path
        session: Database session
    
    Returns:
        APIKey: The API key
    
    Raises:
        HTTPException: 404 if key not found or doesn't belong to project
    """
    repo = APIKeyRepository(session)
    api_key = await repo.get_by_id(key_id)
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "API_KEY_NOT_FOUND",
                "message": f"API key with ID {key_id} not found",
            },
        )
    
    # Validate key belongs to project
    if api_key.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "API_KEY_NOT_FOUND",
                "message": f"API key with ID {key_id} not found in project {project_id}",
            },
        )
    
    return api_key


# ============================================================================
# Endpoints
# ============================================================================


@router.post(
    "",
    response_model=APIKeyCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create API key",
    description="""
Create a new API key for the project.

**🔑 Authorization**: Super admin OR project owner (via project API key)

The full API key is returned only once in the response. Save it securely!

**Security Notes:**
- The full key is never stored in the database (only a bcrypt hash)
- The key_prefix is stored for fast lookups
- Keys can have optional expiration dates
- Keys can be revoked at any time

**Rate Limiting:**
- You can set a custom rate limit per key
- If not set, the default project rate limit applies
    """,
)
async def create_api_key(
    request: Request,
    project: Annotated[Project, Depends(get_project_or_404)],
    data: APIKeyCreate,
    session: AsyncSession = Depends(get_async_session),
) -> APIKeyCreateResponse:
    """
    Create a new API key for the project.

    Args:
        request: FastAPI request object
        project: Project from dependency
        data: API key creation data
        session: Database session

    Returns:
        APIKeyCreateResponse: Created API key with full key
    """
    try:
        # Generate API key
        full_key, key_hash, key_prefix = generate_api_key()

        # Create API key in database
        repo = APIKeyRepository(session)
        api_key = await repo.create(
            project_id=project.id,
            key_hash=key_hash,
            key_prefix=key_prefix,
            name=data.name,
            description=data.description,
            expires_at=data.expires_at,
            rate_limit_override=data.rate_limit_override,
            metadata=data.metadata,
        )

        await session.commit()

        auth_type = "Super Admin" if is_super_admin(request) else "Project Owner"
        logger.info(
            f"[{auth_type}] API key created: ID {api_key.id}, Project: {project.slug}, "
            f"Name: {data.name}"
        )
        
        # Return response with full key
        response_data = api_key.to_dict()
        response_data["full_key"] = full_key
        
        return APIKeyCreateResponse(**response_data)
        
    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to create API key: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "API_KEY_CREATION_FAILED",
                "message": "Failed to create API key",
            },
        )


@router.get(
    "",
    response_model=APIKeyListResponse,
    summary="List API keys",
    description="""
List all API keys for the project.

Returns both active and inactive keys by default.
The full key is never returned (only the key_prefix for identification).
    """,
)
async def list_api_keys(
    project: Annotated[Project, Depends(get_project_or_404)],
    include_inactive: bool = True,
    session: AsyncSession = Depends(get_async_session),
) -> APIKeyListResponse:
    """
    List all API keys for the project.
    
    Args:
        project: Project from dependency
        include_inactive: Whether to include inactive keys
        session: Database session
    
    Returns:
        APIKeyListResponse: List of API keys
    """
    try:
        repo = APIKeyRepository(session)
        api_keys = await repo.list_by_project(
            project_id=project.id,
            include_inactive=include_inactive
        )
        
        return APIKeyListResponse(
            total=len(api_keys),
            items=[APIKeyResponse.model_validate(key) for key in api_keys]
        )
        
    except Exception as e:
        logger.error(f"Failed to list API keys: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "API_KEY_LIST_FAILED",
                "message": "Failed to list API keys",
            },
        )


@router.get(
    "/{key_id}",
    response_model=APIKeyResponse,
    summary="Get API key",
    description="""
Get details of a specific API key.

The full key is never returned (only the key_prefix for identification).
    """,
)
async def get_api_key(
    api_key: Annotated[APIKey, Depends(get_api_key_or_404)],
) -> APIKeyResponse:
    """
    Get details of a specific API key.
    
    Args:
        api_key: API key from dependency
    
    Returns:
        APIKeyResponse: API key details
    """
    return APIKeyResponse.model_validate(api_key)


@router.patch(
    "/{key_id}",
    response_model=APIKeyResponse,
    summary="Update API key",
    description="""
Update an API key.

You can update:
- Name and description
- Active status (set to false to revoke)
- Rate limit override
- Metadata

**Note:** You cannot change the key itself. To rotate a key, create a new one and revoke the old one.
    """,
)
async def update_api_key(
    api_key: Annotated[APIKey, Depends(get_api_key_or_404)],
    data: APIKeyUpdate,
    session: AsyncSession = Depends(get_async_session),
) -> APIKeyResponse:
    """
    Update an API key.
    
    Args:
        api_key: API key from dependency
        data: Update data
        session: Database session
    
    Returns:
        APIKeyResponse: Updated API key
    """
    try:
        repo = APIKeyRepository(session)
        
        # Update fields
        updated_key = await repo.update(
            api_key=api_key,
            name=data.name,
            description=data.description,
            is_active=data.is_active,
            rate_limit_override=data.rate_limit_override,
            metadata=data.metadata,
        )
        
        await session.commit()
        
        logger.info(f"API key updated: ID {api_key.id}")
        
        return APIKeyResponse.model_validate(updated_key)
        
    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to update API key: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "API_KEY_UPDATE_FAILED",
                "message": "Failed to update API key",
            },
        )


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete API key",
    description="""
Permanently delete an API key.

**Warning:** This action cannot be undone. The key will be immediately invalidated
and removed from the database.

**Alternative:** Consider using PATCH to set `is_active: false` instead, which
allows you to keep the key record for audit purposes.
    """,
)
async def delete_api_key(
    api_key: Annotated[APIKey, Depends(get_api_key_or_404)],
    session: AsyncSession = Depends(get_async_session),
) -> None:
    """
    Delete an API key permanently.
    
    Args:
        api_key: API key from dependency
        session: Database session
    """
    try:
        repo = APIKeyRepository(session)
        await repo.delete(api_key)
        await session.commit()
        
        logger.info(f"API key deleted: ID {api_key.id}")
        
    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to delete API key: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "API_KEY_DELETE_FAILED",
                "message": "Failed to delete API key",
            },
        )
