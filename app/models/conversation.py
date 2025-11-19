"""
Conversation models for managing multi-turn conversations.

Supports Telegram, WhatsApp, Web, Mobile, and API platforms.
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Index, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid

from app.core.database import Base


class Conversation(Base):
    """
    Conversation model for tracking conversations across platforms.

    Supports multiple platforms (Telegram, WhatsApp, Web, Mobile, API)
    and maintains conversation context for multi-turn interactions.

    Attributes:
        id: Primary key (UUID)
        project_id: Foreign key to projects
        platform: Platform identifier ('telegram', 'whatsapp', 'web', 'mobile', 'api')
        platform_user_id: External user ID from platform
        platform_chat_id: Chat/channel ID (optional, for group chats)
        title: Conversation title
        is_active: Whether conversation is active
        metadata: Additional metadata (JSON)
        created_at: Creation timestamp
        updated_at: Last update timestamp
        last_message_at: Last message timestamp

    Relationships:
        project: Project the conversation belongs to
        messages: List of messages in this conversation
    """
    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    platform = Column(String(50), nullable=False)
    platform_user_id = Column(String(255), nullable=False)
    platform_chat_id = Column(String(255), nullable=True)
    title = Column(String(255), nullable=True)
    is_active = Column(Boolean, nullable=False, server_default='true')
    extra_metadata = Column("metadata", JSONB, nullable=False, server_default='{}')
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    last_message_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    # project = relationship("Project", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")

    # Check constraints
    __table_args__ = (
        CheckConstraint(
            "platform IN ('telegram', 'whatsapp', 'web', 'mobile', 'api')",
            name="chk_conv_platform"
        ),
    )

    def __repr__(self):
        return f"<Conversation(id={self.id}, platform={self.platform}, project_id={self.project_id})>"


class Message(Base):
    """
    Message model for conversation turns.

    Stores both user and assistant messages with RAG source attribution.

    Attributes:
        id: Primary key
        conversation_id: Foreign key to conversations
        role: Message role ('user' or 'assistant')
        content: Message content
        sources: Retrieved chunks/sources (for assistant messages)
        llm_metadata: LLM generation metadata (model, tokens, cost, etc.)
        metadata: Additional metadata (JSON)
        created_at: Creation timestamp

    Relationships:
        conversation: Parent conversation
    """
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    sources = Column(JSONB, nullable=True)  # RAG source attribution
    llm_metadata = Column(JSONB, nullable=True)  # LLM generation metadata
    extra_metadata = Column("metadata", JSONB, nullable=False, server_default='{}')
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    # Relationships
    conversation = relationship("Conversation", back_populates="messages")

    # Check constraints
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="chk_messages_role"
        ),
        CheckConstraint(
            "length(trim(content)) > 0",
            name="chk_messages_content_not_empty"
        ),
    )

    def __repr__(self):
        return f"<Message(id={self.id}, conversation_id={self.conversation_id}, role={self.role})>"


# Keep old name for backward compatibility
ConversationTurn = Message
