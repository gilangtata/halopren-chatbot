"""
SQLAlchemy ORM models for RAG Factory Template.

This module contains all database models for the application.
Simplified schema: 6 tables (Projects, API Keys, Documents, Chunks, Conversations, Messages)
"""

from app.models.project import Project
from app.models.api_key import APIKey
from app.models.document import Document, Chunk, DocumentChunk  # DocumentChunk is alias for backward compatibility
from app.models.conversation import Conversation, Message, ConversationTurn  # ConversationTurn is alias for backward compatibility

__all__ = [
    # Multi-tenant
    "Project",
    "APIKey",

    # Documents & RAG
    "Document",
    "Chunk",
    "DocumentChunk",  # Backward compatibility

    # Conversations
    "Conversation",
    "Message",
    "ConversationTurn",  # Backward compatibility
]
