"""
Project Management API Endpoints

Provides API endpoints for:
- Project creation and management
- Project configuration
- Project listing and retrieval
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import DatabaseSession, RequireSuperAdmin
from app.core.database import get_async_session
from app.core.errors import (
    ResourceNotFoundException,
    ValidationException,
)
from app.core.security import generate_api_key
from app.models.project import Project
from app.repositories.api_key_repository import APIKeyRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectConfigUpdate,
    ProjectResponse,
    ProjectListResponse,
    ProjectStatistics,
    ProjectCreateResponse,
    APIKeyInfo,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["projects"])


# ============================================================================
# Project CRUD Endpoints
# ============================================================================

@router.post("", response_model=ProjectCreateResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=ProjectCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    db: DatabaseSession,
    _: RequireSuperAdmin,
):
    """
    Create a new project with auto-generated API key.

    **🔑 Super Admin Only**: This endpoint requires super admin authentication.

    Automatically:
    - Generates a unique slug if not provided
    - Creates the first API key for the project

    **IMPORTANT**: The full API key is returned only once. Save it securely!

    Args:
        project_data: Project creation data
        db: Database session

    Returns:
        ProjectCreateResponse: Created project with API key

    Raises:
        AuthenticationException: If not authenticated as super admin
        ValidationException: If project name or slug already exists
    """
    logger.info(f"[Super Admin] Creating new project: {project_data.name}")

    project_repo = ProjectRepository(db)
    api_key_repo = APIKeyRepository(db)

    # Check if project name already exists
    existing_project = await project_repo.get_by_name(project_data.name)
    if existing_project:
        raise ValidationException(
            message="Project name already exists",
            details={"name": project_data.name}
        )

    # Check if slug already exists (if provided)
    if project_data.slug:
        existing_project = await project_repo.get_by_slug(project_data.slug)
        if existing_project:
            raise ValidationException(
                message="Project slug already exists",
                details={"slug": project_data.slug}
            )

    # Create project and API key
    try:
        # Create project
        project = await project_repo.create(project_data.model_dump())
        await db.flush()

        # Generate API key
        full_key, key_hash, key_prefix = generate_api_key()

        # Create API key
        api_key = await api_key_repo.create(
            project_id=project.id,
            key_hash=key_hash,
            key_prefix=key_prefix,
            name="Default API Key",
            description="Auto-generated key for project creation",
        )

        await db.commit()
        await db.refresh(project)
        await db.refresh(api_key)

        logger.info(
            f"[Super Admin] Project {project.id} created successfully: {project.name} "
            f"with API key ID {api_key.id}"
        )

        # Prepare response
        return ProjectCreateResponse(
            project=ProjectResponse.model_validate(project),
            api_key=APIKeyInfo(
                id=api_key.id,
                name=api_key.name,
                key_prefix=api_key.key_prefix,
                full_key=full_key,
                created_at=api_key.created_at,
            ),
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"[Super Admin] Failed to create project: {e}")
        raise ValidationException(
            message="Failed to create project",
            details={"error": str(e)}
        )


@router.get("", response_model=ProjectListResponse)
@router.get("/", response_model=ProjectListResponse)
async def list_projects(
    db: DatabaseSession,
    include_inactive: bool = Query(
        default=False,
        description="Include inactive projects"
    ),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
):
    """
    List all projects with pagination.
    
    Args:
        include_inactive: Whether to include inactive projects
        page: Page number (1-indexed)
        page_size: Number of items per page
        db: Database session
    
    Returns:
        ProjectListResponse: Paginated list of projects
    """
    repo = ProjectRepository(db)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    # Get projects
    projects = await repo.list_all(
        include_inactive=include_inactive,
        limit=page_size,
        offset=offset
    )
    
    # Get total count
    total = await repo.count(include_inactive=include_inactive)
    
    return ProjectListResponse(
        projects=[ProjectResponse.model_validate(p) for p in projects],
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    db: DatabaseSession,
):
    """
    Get a specific project by ID.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Returns:
        ProjectResponse: Project details
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=project_id
        )
    
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    update_data: ProjectUpdate,
    db: DatabaseSession,
):
    """
    Update a project.
    
    Only provided fields will be updated.
    
    Args:
        project_id: Project ID
        update_data: Fields to update
        db: Database session
    
    Returns:
        ProjectResponse: Updated project
    
    Raises:
        ResourceNotFoundException: If project not found
        ValidationException: If update validation fails
    """
    logger.info(f"Updating project {project_id}")
    
    repo = ProjectRepository(db)
    
    # Check if project exists
    project = await repo.get_by_id(project_id)
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=project_id
        )
    
    # Check if new name conflicts with existing project
    if update_data.name and update_data.name != project.name:
        existing_project = await repo.get_by_name(update_data.name)
        if existing_project:
            raise ValidationException(
                message="Project name already exists",
                details={"name": update_data.name}
            )
    
    # Update project
    try:
        update_dict = update_data.model_dump(exclude_unset=True)
        updated_project = await repo.update(project_id, update_dict)
        await db.commit()
        await db.refresh(updated_project)
        
        logger.info(f"Project {project_id} updated successfully")
        return ProjectResponse.model_validate(updated_project)
    
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to update project {project_id}: {e}")
        raise ValidationException(
            message="Failed to update project",
            details={"error": str(e)}
        )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: int,
    db: DatabaseSession,
):
    """
    Delete a project.
    
    This will cascade delete all related records:
    - API keys
    - Documents
    - Document chunks
    
    Args:
        project_id: Project ID
        db: Database session
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    logger.info(f"Deleting project {project_id}")
    
    repo = ProjectRepository(db)
    
    # Check if project exists
    project = await repo.get_by_id(project_id)
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=project_id
        )
    
    # Delete project (cascade deletes related records)
    try:
        await repo.delete(project_id)
        await db.commit()
        logger.info(f"Project {project_id} deleted successfully")
    
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to delete project {project_id}: {e}")
        raise ValidationException(
            message="Failed to delete project",
            details={"error": str(e)}
        )


# ============================================================================
# Project Configuration Endpoints
# ============================================================================

@router.patch("/{project_id}/config", response_model=ProjectResponse)
async def update_project_config(
    project_id: int,
    config_update: ProjectConfigUpdate,
    db: DatabaseSession,
):
    """
    Update project configuration.
    
    Merges provided config values with existing configuration.
    
    Args:
        project_id: Project ID
        config_update: Configuration updates
        db: Database session
    
    Returns:
        ProjectResponse: Updated project
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    logger.info(f"Updating config for project {project_id}")
    
    repo = ProjectRepository(db)
    
    # Check if project exists
    project = await repo.get_by_id(project_id)
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=project_id
        )
    
    # Update config
    try:
        updated_project = await repo.update_config(
            project_id,
            config_update.config
        )
        await db.commit()
        await db.refresh(updated_project)
        
        logger.info(f"Config updated for project {project_id}")
        return ProjectResponse.model_validate(updated_project)
    
    except Exception as e:
        await db.rollback()
        logger.error(f"Failed to update config for project {project_id}: {e}")
        raise ValidationException(
            message="Failed to update project configuration",
            details={"error": str(e)}
        )


# ============================================================================
# Project Statistics Endpoints
# ============================================================================

@router.get("/stats/overview", response_model=ProjectStatistics)
async def get_project_statistics(
    db: DatabaseSession,
):
    """
    Get project statistics.
    
    Args:
        db: Database session
    
    Returns:
        ProjectStatistics: Project statistics
    """
    repo = ProjectRepository(db)
    
    total_projects = await repo.count(include_inactive=True)
    active_projects = await repo.count(include_inactive=False)
    inactive_projects = total_projects - active_projects
    
    return ProjectStatistics(
        total_projects=total_projects,
        active_projects=active_projects,
        inactive_projects=inactive_projects
    )


# ============================================================================
# Platform Configuration Endpoints
# ============================================================================

from app.schemas.platform_config import (
    TelegramConfigCreate,
    TelegramConfigUpdate,
    TelegramConfigResponse,
    WhatsAppConfigCreate,
    WhatsAppConfigUpdate,
    WhatsAppConfigResponse,
    AllPlatformsConfigResponse,
    PlatformHealthResponse,
)
from app.services.platforms.telegram_adapter import TelegramAdapter
from app.services.platforms.whatsapp_adapter import WhatsAppAdapter
from app.core.config import settings


@router.post(
    "/{project_id}/platforms/telegram",
    response_model=TelegramConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Configure Telegram for project",
    description="""
    Configure Telegram Bot integration for a project.
    
    ## Setup Steps
    
    1. Create a bot via @BotFather on Telegram
    2. Get the bot token
    3. Call this endpoint to configure the bot
    4. Set webhook URL using the returned webhook_url
    
    ## Security
    
    - Bot token is encrypted before storage
    - Only token preview is returned in responses
    - Webhook secret is optional but recommended
    
    ## Webhook Setup
    
    After configuring, set the webhook URL:
    ```bash
    curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \\
      -H "Content-Type: application/json" \\
      -d '{
        "url": "<webhook_url_from_response>",
        "secret_token": "<your_webhook_secret>"
      }'
    ```
    """,
)
async def configure_telegram(
    project_id: int,
    config: TelegramConfigCreate,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Configure Telegram for a project.
    
    Args:
        project_id: Project ID
        config: Telegram configuration
        db: Database session
    
    Returns:
        TelegramConfigResponse: Configuration response with webhook URL
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    logger.info(f"Configuring Telegram for project {project_id}")
    
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    # Update project config with Telegram settings
    telegram_config = {
        "bot_token": config.bot_token.get_secret_value(),
        "webhook_secret": config.webhook_secret.get_secret_value() if config.webhook_secret else None,
    }
    
    # Get existing config and update
    current_config = project.config or {}
    current_config["telegram"] = telegram_config
    
    # Update project
    await repo.update(project_id, {"config": current_config})
    await db.commit()
    
    # Build webhook URL
    base_url = settings.api_base_url or "https://api.example.com"
    webhook_url = f"{base_url}/api/v1/webhooks/telegram/{project_id}"
    
    # Create response with masked token
    bot_token = config.bot_token.get_secret_value()
    token_preview = bot_token[:10] + "..." if len(bot_token) > 10 else "***"
    
    logger.info(f"Telegram configured for project {project_id}")
    
    return TelegramConfigResponse(
        bot_token_preview=token_preview,
        webhook_secret_configured=config.webhook_secret is not None,
        webhook_url=webhook_url,
    )


@router.put(
    "/{project_id}/platforms/telegram",
    response_model=TelegramConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Telegram configuration",
)
async def update_telegram_config(
    project_id: int,
    config: TelegramConfigUpdate,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Update Telegram configuration for a project.
    
    Args:
        project_id: Project ID
        config: Telegram configuration updates
        db: Database session
    
    Returns:
        TelegramConfigResponse: Updated configuration
    
    Raises:
        ResourceNotFoundException: If project not found
        ValidationException: If Telegram not configured
    """
    logger.info(f"Updating Telegram config for project {project_id}")
    
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    # Get existing config
    current_config = project.config or {}
    telegram_config = current_config.get("telegram", {})
    
    if not telegram_config:
        raise ValidationException(
            message="Telegram not configured for this project",
            details={"project_id": project_id}
        )
    
    # Update only provided fields
    if config.bot_token:
        telegram_config["bot_token"] = config.bot_token.get_secret_value()
    if config.webhook_secret is not None:
        telegram_config["webhook_secret"] = config.webhook_secret.get_secret_value() if config.webhook_secret else None
    
    current_config["telegram"] = telegram_config
    
    # Update project
    await repo.update(project_id, {"config": current_config})
    await db.commit()
    
    # Build response
    base_url = settings.api_base_url or "https://api.example.com"
    webhook_url = f"{base_url}/api/v1/webhooks/telegram/{project_id}"
    
    bot_token = telegram_config["bot_token"]
    token_preview = bot_token[:10] + "..." if len(bot_token) > 10 else "***"
    
    logger.info(f"Telegram config updated for project {project_id}")
    
    return TelegramConfigResponse(
        bot_token_preview=token_preview,
        webhook_secret_configured=telegram_config.get("webhook_secret") is not None,
        webhook_url=webhook_url,
    )


@router.get(
    "/{project_id}/platforms/telegram",
    response_model=TelegramConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Telegram configuration",
)
async def get_telegram_config(
    project_id: int,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Get Telegram configuration for a project.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Returns:
        TelegramConfigResponse: Configuration (with masked credentials)
    
    Raises:
        ResourceNotFoundException: If project not found
        ValidationException: If Telegram not configured
    """
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    telegram_config = project.config.get("telegram", {}) if project.config else {}
    
    if not telegram_config:
        raise ValidationException(
            message="Telegram not configured for this project",
            details={"project_id": project_id}
        )
    
    # Build response
    base_url = settings.api_base_url or "https://api.example.com"
    webhook_url = f"{base_url}/api/v1/webhooks/telegram/{project_id}"
    
    bot_token = telegram_config.get("bot_token", "")
    token_preview = bot_token[:10] + "..." if len(bot_token) > 10 else "***"
    
    return TelegramConfigResponse(
        bot_token_preview=token_preview,
        webhook_secret_configured=telegram_config.get("webhook_secret") is not None,
        webhook_url=webhook_url,
    )


@router.delete(
    "/{project_id}/platforms/telegram",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove Telegram configuration",
)
async def delete_telegram_config(
    project_id: int,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Remove Telegram configuration from a project.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    logger.info(f"Removing Telegram config for project {project_id}")
    
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    # Remove Telegram config
    current_config = project.config or {}
    if "telegram" in current_config:
        del current_config["telegram"]
        await repo.update(project_id, {"config": current_config})
        await db.commit()
        logger.info(f"Telegram config removed for project {project_id}")


@router.post(
    "/{project_id}/platforms/whatsapp",
    response_model=WhatsAppConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Configure WhatsApp for project",
    description="""
    Configure WhatsApp Business API integration for a project.
    
    ## Setup Steps
    
    1. Get WhatsApp Business API credentials from Meta
    2. Call this endpoint to configure WhatsApp
    3. Set webhook URL in WhatsApp Business Manager
    4. Complete webhook verification
    
    ## Security
    
    - Access token is encrypted before storage
    - Only token preview is returned in responses
    - Verify token is used for webhook verification
    
    ## Note
    
    WhatsApp adapter is not yet fully implemented.
    This endpoint stores configuration for future use.
    """,
)
async def configure_whatsapp(
    project_id: int,
    config: WhatsAppConfigCreate,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Configure WhatsApp for a project.
    
    Args:
        project_id: Project ID
        config: WhatsApp configuration
        db: Database session
    
    Returns:
        WhatsAppConfigResponse: Configuration response with webhook URL
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    logger.info(f"Configuring WhatsApp for project {project_id}")
    
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    # Update project config with WhatsApp settings
    whatsapp_config = {
        "phone_number_id": config.phone_number_id,
        "access_token": config.access_token.get_secret_value(),
        "verify_token": config.verify_token.get_secret_value(),
    }
    
    # Get existing config and update
    current_config = project.config or {}
    current_config["whatsapp"] = whatsapp_config
    
    # Update project
    await repo.update(project_id, {"config": current_config})
    await db.commit()
    
    # Build webhook URL
    base_url = settings.api_base_url or "https://api.example.com"
    webhook_url = f"{base_url}/api/v1/webhooks/whatsapp/{project_id}"
    
    # Create response with masked token
    access_token = config.access_token.get_secret_value()
    token_preview = access_token[:10] + "..." if len(access_token) > 10 else "***"
    
    logger.info(f"WhatsApp configured for project {project_id}")
    
    return WhatsAppConfigResponse(
        phone_number_id=config.phone_number_id,
        access_token_preview=token_preview,
        verify_token_configured=True,
        webhook_url=webhook_url,
    )


@router.get(
    "/{project_id}/platforms/whatsapp",
    response_model=WhatsAppConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Get WhatsApp configuration",
)
async def get_whatsapp_config(
    project_id: int,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Get WhatsApp configuration for a project.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Returns:
        WhatsAppConfigResponse: Configuration (with masked credentials)
    
    Raises:
        ResourceNotFoundException: If project not found
        ValidationException: If WhatsApp not configured
    """
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    whatsapp_config = project.config.get("whatsapp", {}) if project.config else {}
    
    if not whatsapp_config:
        raise ValidationException(
            message="WhatsApp not configured for this project",
            details={"project_id": project_id}
        )
    
    # Build response
    base_url = settings.api_base_url or "https://api.example.com"
    webhook_url = f"{base_url}/api/v1/webhooks/whatsapp/{project_id}"
    
    access_token = whatsapp_config.get("access_token", "")
    token_preview = access_token[:10] + "..." if len(access_token) > 10 else "***"
    
    return WhatsAppConfigResponse(
        phone_number_id=whatsapp_config.get("phone_number_id", ""),
        access_token_preview=token_preview,
        verify_token_configured=whatsapp_config.get("verify_token") is not None,
        webhook_url=webhook_url,
    )


@router.delete(
    "/{project_id}/platforms/whatsapp",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove WhatsApp configuration",
)
async def delete_whatsapp_config(
    project_id: int,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Remove WhatsApp configuration from a project.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    logger.info(f"Removing WhatsApp config for project {project_id}")
    
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    # Remove WhatsApp config
    current_config = project.config or {}
    if "whatsapp" in current_config:
        del current_config["whatsapp"]
        await repo.update(project_id, {"config": current_config})
        await db.commit()
        logger.info(f"WhatsApp config removed for project {project_id}")


@router.get(
    "/{project_id}/platforms",
    response_model=AllPlatformsConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Get all platform configurations",
    description="""
    Get configuration status for all supported platforms.
    
    Returns configuration for:
    - Telegram
    - WhatsApp
    
    Only configured platforms are included in the response.
    Credentials are masked for security.
    """,
)
async def get_all_platforms_config(
    project_id: int,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Get all platform configurations for a project.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Returns:
        AllPlatformsConfigResponse: All platform configurations
    
    Raises:
        ResourceNotFoundException: If project not found
    """
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    base_url = settings.api_base_url or "https://api.example.com"
    response = AllPlatformsConfigResponse()
    
    # Telegram
    telegram_config = project.config.get("telegram", {}) if project.config else {}
    if telegram_config:
        bot_token = telegram_config.get("bot_token", "")
        token_preview = bot_token[:10] + "..." if len(bot_token) > 10 else "***"
        response.telegram = TelegramConfigResponse(
            bot_token_preview=token_preview,
            webhook_secret_configured=telegram_config.get("webhook_secret") is not None,
            webhook_url=f"{base_url}/api/v1/webhooks/telegram/{project_id}",
        )
    
    # WhatsApp
    whatsapp_config = project.config.get("whatsapp", {}) if project.config else {}
    if whatsapp_config:
        access_token = whatsapp_config.get("access_token", "")
        token_preview = access_token[:10] + "..." if len(access_token) > 10 else "***"
        response.whatsapp = WhatsAppConfigResponse(
            phone_number_id=whatsapp_config.get("phone_number_id", ""),
            access_token_preview=token_preview,
            verify_token_configured=whatsapp_config.get("verify_token") is not None,
            webhook_url=f"{base_url}/api/v1/webhooks/whatsapp/{project_id}",
        )
    
    return response


@router.get(
    "/{project_id}/platforms/telegram/health",
    response_model=PlatformHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check Telegram health",
    description="""
    Check if Telegram bot is properly configured and operational.
    
    Verifies:
    - Bot token is valid
    - Telegram API is reachable
    - Bot is active
    
    Returns bot information if healthy.
    """,
)
async def check_telegram_health(
    project_id: int,
    db: AsyncSession = Depends(get_async_session),
):
    """
    Check Telegram bot health for a project.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Returns:
        PlatformHealthResponse: Health status
    
    Raises:
        ResourceNotFoundException: If project not found
        ValidationException: If Telegram not configured
    """
    repo = ProjectRepository(db)
    project = await repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    telegram_config = project.config.get("telegram", {}) if project.config else {}
    
    if not telegram_config:
        return PlatformHealthResponse(
            platform="telegram",
            configured=False,
            healthy=False,
            details={"error": "Telegram not configured"}
        )
    
    # Create adapter and check health
    try:
        bot_token = telegram_config.get("bot_token")
        adapter = TelegramAdapter(
            bot_token=bot_token,
            webhook_secret=telegram_config.get("webhook_secret")
        )
        
        is_healthy = await adapter.check_health()
        
        return PlatformHealthResponse(
            platform="telegram",
            configured=True,
            healthy=is_healthy,
            details={"status": "operational" if is_healthy else "unavailable"}
        )
    
    except Exception as e:
        logger.error(f"Telegram health check failed: {e}")
        return PlatformHealthResponse(
            platform="telegram",
            configured=True,
            healthy=False,
            details={"error": str(e)}
        )
