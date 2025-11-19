"""
Pydantic schemas for conversation API endpoints.

Defines request and response models for conversation operations.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ConversationTurnResponse(BaseModel):
    """Schema for conversation turn response."""
    
    id: int = Field(..., description="Turn ID")
    conversation_id: UUID = Field(..., description="Conversation UUID")
    role: str = Field(..., description="Role (user or assistant)")
    content: str = Field(..., description="Message content")
    context_used: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Retrieved chunks/sources used (for assistant turns)"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata"
    )
    created_at: datetime = Field(..., description="Creation timestamp")
    
    model_config = {
        "from_attributes": True
    }


class ConversationResponse(BaseModel):
    """Schema for conversation response."""
    
    id: UUID = Field(..., description="Conversation UUID")
    project_id: int = Field(..., description="Project ID")
    platform: str = Field(..., description="Platform (telegram, whatsapp, api, web)")
    platform_user_id: str = Field(..., description="External user ID")
    platform_chat_id: Optional[str] = Field(None, description="Chat/channel ID")
    title: Optional[str] = Field(None, description="Conversation title")
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata"
    )
    is_active: bool = Field(..., description="Whether conversation is active")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    last_message_at: Optional[datetime] = Field(
        None,
        description="Timestamp of last message"
    )
    
    model_config = {
        "from_attributes": True
    }


class ConversationWithTurnsResponse(ConversationResponse):
    """Schema for conversation response with turns included."""
    
    turns: List[ConversationTurnResponse] = Field(
        default_factory=list,
        description="Conversation turns"
    )


class ConversationHistoryResponse(BaseModel):
    """Schema for conversation history response."""
    
    conversation_id: UUID = Field(..., description="Conversation UUID")
    history: List[Dict[str, Any]] = Field(
        ...,
        description="List of conversation turns"
    )
    total_turns: int = Field(..., description="Total number of turns")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "conversation_id": "123e4567-e89b-12d3-a456-426614174000",
                "history": [
                    {
                        "role": "user",
                        "content": "What is RAG?",
                        "timestamp": "2025-11-12T10:00:00Z"
                    },
                    {
                        "role": "assistant",
                        "content": "RAG stands for Retrieval-Augmented Generation...",
                        "timestamp": "2025-11-12T10:00:05Z"
                    }
                ],
                "total_turns": 2
            }
        }
    }


class ConversationMetadataUpdate(BaseModel):
    """Schema for updating conversation metadata."""
    
    metadata: Dict[str, Any] = Field(
        ...,
        description="Metadata updates (merged with existing metadata)"
    )


class ConversationTitleUpdate(BaseModel):
    """Schema for updating conversation title."""
    
    title: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="New conversation title"
    )
    
    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        """Validate title is not empty after stripping."""
        if not v or not v.strip():
            raise ValueError("Title cannot be empty")
        return v.strip()


class ConversationStatsResponse(BaseModel):
    """Schema for conversation statistics."""
    
    conversation_id: UUID = Field(..., description="Conversation UUID")
    project_id: int = Field(..., description="Project ID")
    platform: str = Field(..., description="Platform")
    is_active: bool = Field(..., description="Whether conversation is active")
    total_turns: int = Field(..., description="Total number of turns")
    user_turns: int = Field(..., description="Number of user turns")
    assistant_turns: int = Field(..., description="Number of assistant turns")
    created_at: Optional[str] = Field(None, description="Creation timestamp")
    last_message_at: Optional[str] = Field(None, description="Last message timestamp")


class ConversationListResponse(BaseModel):
    """Schema for paginated conversation list response."""
    
    conversations: List[ConversationResponse] = Field(
        ...,
        description="List of conversations"
    )
    total: int = Field(..., description="Total number of conversations")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    
    @property
    def total_pages(self) -> int:
        """Calculate total number of pages."""
        if self.page_size == 0:
            return 0
        return (self.total + self.page_size - 1) // self.page_size


class ClearHistoryRequest(BaseModel):
    """Schema for clearing conversation history."""
    
    keep_last_n: int = Field(
        default=0,
        ge=0,
        description="Number of most recent turns to keep (0 = clear all)"
    )


class ClearHistoryResponse(BaseModel):
    """Schema for clear history response."""
    
    conversation_id: UUID = Field(..., description="Conversation UUID")
    deleted_turns: int = Field(..., description="Number of turns deleted")
    remaining_turns: int = Field(..., description="Number of turns remaining")


class ArchiveConversationResponse(BaseModel):
    """Schema for archive conversation response."""
    
    conversation_id: UUID = Field(..., description="Conversation UUID")
    is_active: bool = Field(..., description="Whether conversation is active")
    archived_at: datetime = Field(..., description="Archive timestamp")
