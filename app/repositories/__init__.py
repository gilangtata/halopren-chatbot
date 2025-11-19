"""
Repository layer for database operations.

Provides optimized data access patterns for bulk operations and queries.
"""

from app.repositories.document_repository import DocumentRepository, ChunkRepository, ProcessingJobRepository
# NOTE: ContentRepository commented out - content model doesn't exist
# from app.repositories.content_repository import ContentRepository
# from app.repositories.content_history import ContentHistoryRepository  # Legacy - deprecated
from app.repositories.conversation_repository import ConversationRepository

__all__ = [
    "DocumentRepository",
    "ChunkRepository",
    "ProcessingJobRepository",
    # "ContentRepository",  # NEW - recommended (DISABLED - model missing)
    # "ContentHistoryRepository",  # DEPRECATED - use ContentRepository instead
    "ConversationRepository",
]
