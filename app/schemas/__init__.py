"""
Pydantic Schemas Package

Exports all Pydantic schemas for API validation and serialization.
"""

# Document schemas
from app.schemas.document import (
    DocumentCreate,
    DocumentUpdate,
    DocumentResponse,
    DocumentListResponse,
    ChunkResponse,
    ChunkWithSimilarity,
    ProcessingJobResponse,
    ProcessDocumentRequest,
    ProcessDocumentResponse,
    ProcessingStatusResponse,
    DocumentStatistics,
    SearchRequest,
    SearchResponse,
)

# Conversation schemas
from app.schemas.conversation import (
    ConversationTurnResponse,
    ConversationResponse,
    ConversationWithTurnsResponse,
    ConversationHistoryResponse,
    ConversationMetadataUpdate,
    ConversationTitleUpdate,
    ConversationStatsResponse,
    ConversationListResponse,
    ClearHistoryRequest,
    ClearHistoryResponse,
    ArchiveConversationResponse,
)

# Project schemas
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
)

# API Key schemas
from app.schemas.api_key import (
    APIKeyCreate,
    APIKeyResponse,
    APIKeyListResponse,
    APIKeyUpdate,
)

# Chat schemas
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    # StreamChunk,  # Doesn't exist in chat.py
)

# Platform config schemas
from app.schemas.platform_config import (
    PlatformConfigRequest,
    PlatformConfigResponse,
    TelegramConfigCreate,
    TelegramConfigUpdate,
    TelegramConfigResponse,
    WhatsAppConfigCreate,
    WhatsAppConfigUpdate,
    WhatsAppConfigResponse,
    AllPlatformsConfigResponse,
    PlatformHealthResponse,
)


__all__ = [
    # Document schemas
    "DocumentCreate",
    "DocumentUpdate",
    "DocumentResponse",
    "DocumentListResponse",
    "ChunkResponse",
    "ChunkWithSimilarity",
    "ProcessingJobResponse",
    "ProcessDocumentRequest",
    "ProcessDocumentResponse",
    "ProcessingStatusResponse",
    "DocumentStatistics",
    "SearchRequest",
    "SearchResponse",
    # Conversation schemas
    "ConversationTurnResponse",
    "ConversationResponse",
    "ConversationWithTurnsResponse",
    "ConversationHistoryResponse",
    "ConversationMetadataUpdate",
    "ConversationTitleUpdate",
    "ConversationStatsResponse",
    "ConversationListResponse",
    "ClearHistoryRequest",
    "ClearHistoryResponse",
    "ArchiveConversationResponse",
    # Project schemas
    "ProjectCreate",
    "ProjectUpdate",
    "ProjectResponse",
    "ProjectListResponse",
    # API Key schemas
    "APIKeyCreate",
    "APIKeyResponse",
    "APIKeyListResponse",
    "APIKeyUpdate",
    # Chat schemas
    "ChatRequest",
    "ChatResponse",
    # "StreamChunk",  # Doesn't exist
    # Platform config schemas
    "PlatformConfigRequest",
    "PlatformConfigResponse",
    "TelegramConfigCreate",
    "TelegramConfigUpdate",
    "TelegramConfigResponse",
    "WhatsAppConfigCreate",
    "WhatsAppConfigUpdate",
    "WhatsAppConfigResponse",
    "AllPlatformsConfigResponse",
    "PlatformHealthResponse",
]
