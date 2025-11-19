"""
Conversation Management API Endpoints

Provides API endpoints for:
- Conversation retrieval
- Conversation history management
- Conversation metadata updates
"""

import logging
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import DatabaseSession
from app.core.database import get_async_session
from app.core.errors import (
    ResourceNotFoundException,
    ValidationException,
)
from app.services.conversation_service import ConversationService
from app.schemas.conversation import (
    ConversationResponse,
    ConversationHistoryResponse,
    ConversationMetadataUpdate,
    ConversationTitleUpdate,
    ConversationStatsResponse,
    ConversationListResponse,
    ClearHistoryRequest,
    ClearHistoryResponse,
    ArchiveConversationResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/conversations", tags=["conversations"])


# ============================================================================
# Conversation Retrieval Endpoints
# ============================================================================

@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: UUID,
    db: DatabaseSession,
):
    """
    Get a conversation by ID.
    
    Args:
        conversation_id: Conversation UUID
        db: Database session
    
    Returns:
        ConversationResponse: Conversation details
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(f"Retrieving conversation {conversation_id}")
    
    service = ConversationService(db)
    conversation = await service.get_conversation(conversation_id)
    
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    return ConversationResponse.model_validate(conversation)


@router.get("/{conversation_id}/history", response_model=ConversationHistoryResponse)
async def get_conversation_history(
    conversation_id: UUID,
    db: DatabaseSession,
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
        description="Maximum number of turns to return"
    ),
    include_context: bool = Query(
        default=False,
        description="Include context_used in response"
    ),
):
    """
    Get conversation history.
    
    Returns conversation turns in chronological order (oldest first).
    
    Args:
        conversation_id: Conversation UUID
        limit: Maximum number of turns to return (default: 10, max: 100)
        include_context: Whether to include context_used in response
        db: Database session
    
    Returns:
        ConversationHistoryResponse: Conversation history
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(f"Retrieving history for conversation {conversation_id}")
    
    service = ConversationService(db)
    
    # Check if conversation exists
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    # Get history
    history = await service.get_history(
        conversation_id=conversation_id,
        limit=limit,
        include_context=include_context
    )
    
    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        history=history,
        total_turns=len(history)
    )


@router.get("/{conversation_id}/stats", response_model=ConversationStatsResponse)
async def get_conversation_stats(
    conversation_id: UUID,
    db: DatabaseSession,
):
    """
    Get conversation statistics.
    
    Args:
        conversation_id: Conversation UUID
        db: Database session
    
    Returns:
        ConversationStatsResponse: Conversation statistics
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(f"Retrieving stats for conversation {conversation_id}")
    
    service = ConversationService(db)
    
    # Check if conversation exists
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    # Get stats
    stats = await service.get_conversation_stats(conversation_id)
    
    return ConversationStatsResponse(**stats)


# ============================================================================
# Conversation History Management Endpoints
# ============================================================================

@router.delete("/{conversation_id}/history", response_model=ClearHistoryResponse)
async def clear_conversation_history(
    conversation_id: UUID,
    db: DatabaseSession,
    request: ClearHistoryRequest = ClearHistoryRequest(),
):
    """
    Clear conversation history.
    
    Optionally keeps the last N turns for context continuity.
    
    Args:
        conversation_id: Conversation UUID
        request: Clear history request with keep_last_n parameter
        db: Database session
    
    Returns:
        ClearHistoryResponse: Number of turns deleted and remaining
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(
        f"Clearing history for conversation {conversation_id} "
        f"(keep_last_n={request.keep_last_n})"
    )
    
    service = ConversationService(db)
    
    # Check if conversation exists
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    # Get current turn count
    stats = await service.get_conversation_stats(conversation_id)
    total_turns_before = stats["total_turns"]
    
    # Clear history
    try:
        deleted_count = await service.clear_history(
            conversation_id=conversation_id,
            keep_last_n=request.keep_last_n
        )
        
        remaining_turns = total_turns_before - deleted_count
        
        logger.info(
            f"Cleared {deleted_count} turns from conversation {conversation_id}, "
            f"{remaining_turns} remaining"
        )
        
        return ClearHistoryResponse(
            conversation_id=conversation_id,
            deleted_turns=deleted_count,
            remaining_turns=remaining_turns
        )
    
    except Exception as e:
        logger.error(f"Failed to clear history for conversation {conversation_id}: {e}")
        raise ValidationException(
            message="Failed to clear conversation history",
            details={"error": str(e)}
        )


# ============================================================================
# Conversation Update Endpoints
# ============================================================================

@router.patch("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation_metadata(
    conversation_id: UUID,
    update_data: ConversationMetadataUpdate,
    db: DatabaseSession,
):
    """
    Update conversation metadata.
    
    Merges provided metadata with existing metadata.
    
    Args:
        conversation_id: Conversation UUID
        update_data: Metadata updates
        db: Database session
    
    Returns:
        ConversationResponse: Updated conversation
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(f"Updating metadata for conversation {conversation_id}")
    
    service = ConversationService(db)
    
    # Check if conversation exists
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    # Update metadata
    try:
        updated_conversation = await service.update_conversation_metadata(
            conversation_id=conversation_id,
            metadata_updates=update_data.metadata
        )
        
        logger.info(f"Metadata updated for conversation {conversation_id}")
        return ConversationResponse.model_validate(updated_conversation)
    
    except Exception as e:
        logger.error(f"Failed to update metadata for conversation {conversation_id}: {e}")
        raise ValidationException(
            message="Failed to update conversation metadata",
            details={"error": str(e)}
        )


@router.patch("/{conversation_id}/title", response_model=ConversationResponse)
async def update_conversation_title(
    conversation_id: UUID,
    title_update: ConversationTitleUpdate,
    db: DatabaseSession,
):
    """
    Update conversation title.
    
    Args:
        conversation_id: Conversation UUID
        title_update: New title
        db: Database session
    
    Returns:
        ConversationResponse: Updated conversation
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(f"Updating title for conversation {conversation_id}")
    
    service = ConversationService(db)
    
    # Check if conversation exists
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    # Update title
    try:
        updated_conversation = await service.update_conversation_title(
            conversation_id=conversation_id,
            title=title_update.title
        )
        
        logger.info(f"Title updated for conversation {conversation_id}")
        return ConversationResponse.model_validate(updated_conversation)
    
    except Exception as e:
        logger.error(f"Failed to update title for conversation {conversation_id}: {e}")
        raise ValidationException(
            message="Failed to update conversation title",
            details={"error": str(e)}
        )


# ============================================================================
# Conversation Archive Endpoint
# ============================================================================

@router.post("/{conversation_id}/archive", response_model=ArchiveConversationResponse)
async def archive_conversation(
    conversation_id: UUID,
    db: DatabaseSession,
):
    """
    Archive a conversation.
    
    Sets is_active to False. History is preserved for audit purposes.
    
    Args:
        conversation_id: Conversation UUID
        db: Database session
    
    Returns:
        ArchiveConversationResponse: Archive confirmation
    
    Raises:
        ResourceNotFoundException: If conversation not found
    """
    logger.info(f"Archiving conversation {conversation_id}")
    
    service = ConversationService(db)
    
    # Check if conversation exists
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        raise ResourceNotFoundException(
            resource="Conversation",
            resource_id=str(conversation_id)
        )
    
    # Archive conversation
    try:
        archived_conversation = await service.archive_conversation(conversation_id)
        
        logger.info(f"Conversation {conversation_id} archived successfully")
        
        return ArchiveConversationResponse(
            conversation_id=conversation_id,
            is_active=archived_conversation.is_active,
            archived_at=archived_conversation.updated_at
        )
    
    except Exception as e:
        logger.error(f"Failed to archive conversation {conversation_id}: {e}")
        raise ValidationException(
            message="Failed to archive conversation",
            details={"error": str(e)}
        )


# ============================================================================
# Project Conversations Endpoint
# ============================================================================

@router.get("/projects/{project_id}/conversations", response_model=ConversationListResponse)
async def list_project_conversations(
    project_id: int,
    db: DatabaseSession,
    platform: Optional[str] = Query(
        default=None,
        description="Filter by platform (telegram, whatsapp, api, web)"
    ),
    is_active: Optional[bool] = Query(
        default=True,
        description="Filter by active status"
    ),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
):
    """
    List conversations for a project.
    
    Args:
        project_id: Project ID
        platform: Optional platform filter
        is_active: Optional active status filter
        page: Page number (1-indexed)
        page_size: Number of items per page
        db: Database session
    
    Returns:
        ConversationListResponse: Paginated list of conversations
    """
    logger.info(f"Listing conversations for project {project_id}")
    
    service = ConversationService(db)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    # Get conversations
    conversations = await service.list_project_conversations(
        project_id=project_id,
        platform=platform,
        is_active=is_active,
        limit=page_size,
        offset=offset
    )
    
    # For total count, we'd need to add a count method to the service
    # For now, we'll use the length of returned conversations
    # In production, you'd want a separate count query
    total = len(conversations)
    
    return ConversationListResponse(
        conversations=[ConversationResponse.model_validate(c) for c in conversations],
        total=total,
        page=page,
        page_size=page_size
    )
