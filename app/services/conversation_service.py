"""
Conversation service for managing multi-turn conversations.

Provides high-level operations for conversation management including
history retrieval, turn creation, and conversation lifecycle management.
"""

from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.conversation_repository import ConversationRepository
from app.models.conversation import Conversation, ConversationTurn


class ConversationService:
    """
    Service for managing conversations and conversation history.
    
    Handles conversation lifecycle, history management, and turn tracking
    across different platforms (Telegram, WhatsApp, API, Web).
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize conversation service.
        
        Args:
            session: Async database session
        """
        self.session = session
        self.repo = ConversationRepository(session)
    
    async def get_or_create_conversation(
        self,
        project_id: int,
        platform: str,
        platform_user_id: str,
        platform_chat_id: Optional[str] = None,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Conversation:
        """
        Get existing conversation or create a new one.
        
        This is the primary method for obtaining a conversation context.
        It ensures that each unique combination of project, platform, and user
        has exactly one active conversation.
        
        Args:
            project_id: Project ID
            platform: Platform name ('telegram', 'whatsapp', 'api', 'web')
            platform_user_id: External user ID from platform
            platform_chat_id: Optional chat/channel ID
            title: Optional conversation title
            metadata: Optional metadata dictionary
        
        Returns:
            Conversation: Existing or newly created conversation
        
        Example:
            >>> conversation = await service.get_or_create_conversation(
            ...     project_id=1,
            ...     platform='telegram',
            ...     platform_user_id='123456789',
            ...     platform_chat_id='987654321'
            ... )
        """
        # Try to find existing conversation
        conversation = await self.repo.find_conversation(
            project_id=project_id,
            platform=platform,
            platform_user_id=platform_user_id,
            platform_chat_id=platform_chat_id
        )
        
        if conversation:
            return conversation
        
        # Create new conversation
        conversation = await self.repo.create_conversation(
            project_id=project_id,
            platform=platform,
            platform_user_id=platform_user_id,
            platform_chat_id=platform_chat_id,
            title=title,
            metadata=metadata
        )
        
        await self.session.commit()
        return conversation
    
    async def get_conversation(
        self,
        conversation_id: UUID,
        load_turns: bool = False
    ) -> Optional[Conversation]:
        """
        Get a conversation by ID.
        
        Args:
            conversation_id: Conversation UUID
            load_turns: Whether to eagerly load conversation turns
        
        Returns:
            Optional[Conversation]: The conversation if found, None otherwise
        """
        return await self.repo.get_by_id(conversation_id, load_turns=load_turns)
    
    async def get_history(
        self,
        conversation_id: UUID,
        limit: int = 10,
        include_context: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Get recent conversation history.
        
        Returns conversation turns in chronological order (oldest first)
        for use in prompt context.
        
        Args:
            conversation_id: Conversation UUID
            limit: Maximum number of turns to return (default: 10)
            include_context: Whether to include context_used in response
        
        Returns:
            List[Dict]: List of conversation turns with role, content, and timestamp
        
        Example:
            >>> history = await service.get_history(conversation_id, limit=5)
            >>> # Returns:
            >>> [
            ...     {
            ...         "role": "user",
            ...         "content": "What is RAG?",
            ...         "timestamp": "2025-11-12T10:00:00Z"
            ...     },
            ...     {
            ...         "role": "assistant",
            ...         "content": "RAG stands for Retrieval-Augmented Generation...",
            ...         "timestamp": "2025-11-12T10:00:05Z"
            ...     }
            ... ]
        """
        # Get turns in reverse chronological order (most recent first)
        turns = await self.repo.get_turns(
            conversation_id=conversation_id,
            limit=limit
        )
        
        # Reverse to get chronological order (oldest first)
        turns.reverse()
        
        # Format turns for response
        history = []
        for turn in turns:
            turn_data = {
                "role": turn.role,
                "content": turn.content,
                "timestamp": turn.created_at.isoformat() if turn.created_at else None
            }
            
            if include_context and turn.context_used:
                turn_data["context_used"] = turn.context_used
            
            if turn.extra_metadata:
                turn_data["metadata"] = turn.extra_metadata
            
            history.append(turn_data)
        
        return history
    
    async def add_turn(
        self,
        conversation_id: UUID,
        user_message: str,
        assistant_message: str,
        context_used: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> tuple[ConversationTurn, ConversationTurn]:
        """
        Add user and assistant turns to conversation.
        
        This method adds both the user's message and the assistant's response
        as separate turns, maintaining the conversation flow.
        
        Args:
            conversation_id: Conversation UUID
            user_message: User's message content
            assistant_message: Assistant's response content
            context_used: Optional list of retrieved chunks/sources used
            metadata: Optional metadata for both turns
        
        Returns:
            tuple: (user_turn, assistant_turn)
        
        Example:
            >>> user_turn, assistant_turn = await service.add_turn(
            ...     conversation_id=conversation_id,
            ...     user_message="How do I reset my password?",
            ...     assistant_message="To reset your password, follow these steps...",
            ...     context_used=[{"chunk_id": 123, "similarity": 0.95}]
            ... )
        """
        # Create user turn
        user_turn = await self.repo.create_turn(
            conversation_id=conversation_id,
            role="user",
            content=user_message,
            metadata=metadata
        )
        
        # Create assistant turn with context
        assistant_turn = await self.repo.create_turn(
            conversation_id=conversation_id,
            role="assistant",
            content=assistant_message,
            context_used=context_used,
            metadata=metadata
        )
        
        # Update conversation's last_message_at
        await self.repo.update_last_message_at(conversation_id)
        
        await self.session.commit()
        
        return user_turn, assistant_turn
    
    async def clear_history(
        self,
        conversation_id: UUID,
        keep_last_n: int = 0
    ) -> int:
        """
        Clear conversation history.
        
        Optionally keeps the last N turns for context continuity.
        
        Args:
            conversation_id: Conversation UUID
            keep_last_n: Number of most recent turns to keep (default: 0 = clear all)
        
        Returns:
            int: Number of turns deleted
        
        Example:
            >>> # Clear all history
            >>> deleted = await service.clear_history(conversation_id)
            >>> 
            >>> # Keep last 5 turns
            >>> deleted = await service.clear_history(conversation_id, keep_last_n=5)
        """
        deleted_count = await self.repo.delete_turns(
            conversation_id=conversation_id,
            keep_last_n=keep_last_n
        )
        
        await self.session.commit()
        return deleted_count
    
    async def archive_conversation(
        self,
        conversation_id: UUID
    ) -> Optional[Conversation]:
        """
        Archive a conversation by setting is_active to False.
        
        Archived conversations are not deleted but marked as inactive.
        History is preserved for audit purposes.
        
        Args:
            conversation_id: Conversation UUID
        
        Returns:
            Optional[Conversation]: Archived conversation if found, None otherwise
        """
        conversation = await self.repo.archive_conversation(conversation_id)
        
        if conversation:
            await self.session.commit()
        
        return conversation
    
    async def update_conversation_metadata(
        self,
        conversation_id: UUID,
        metadata_updates: Dict[str, Any]
    ) -> Optional[Conversation]:
        """
        Update conversation metadata.
        
        Merges new metadata with existing metadata.
        
        Args:
            conversation_id: Conversation UUID
            metadata_updates: Dictionary of metadata updates
        
        Returns:
            Optional[Conversation]: Updated conversation if found, None otherwise
        """
        conversation = await self.repo.get_by_id(conversation_id)
        if not conversation:
            return None
        
        # Merge metadata
        current_metadata = conversation.extra_metadata or {}
        current_metadata.update(metadata_updates)

        conversation = await self.repo.update_conversation(
            conversation_id,
            {"extra_metadata": current_metadata}
        )
        
        if conversation:
            await self.session.commit()
        
        return conversation
    
    async def update_conversation_title(
        self,
        conversation_id: UUID,
        title: str
    ) -> Optional[Conversation]:
        """
        Update conversation title.
        
        Args:
            conversation_id: Conversation UUID
            title: New title
        
        Returns:
            Optional[Conversation]: Updated conversation if found, None otherwise
        """
        conversation = await self.repo.update_conversation(
            conversation_id,
            {"title": title}
        )
        
        if conversation:
            await self.session.commit()
        
        return conversation
    
    async def list_project_conversations(
        self,
        project_id: int,
        platform: Optional[str] = None,
        is_active: Optional[bool] = True,
        limit: int = 50,
        offset: int = 0
    ) -> List[Conversation]:
        """
        List conversations for a project.
        
        Args:
            project_id: Project ID
            platform: Optional platform filter
            is_active: Optional active status filter (default: True)
            limit: Maximum number of conversations to return
            offset: Number of conversations to skip
        
        Returns:
            List[Conversation]: List of conversations
        """
        return await self.repo.list_by_project(
            project_id=project_id,
            platform=platform,
            is_active=is_active,
            limit=limit,
            offset=offset
        )
    
    async def get_conversation_stats(
        self,
        conversation_id: UUID
    ) -> Dict[str, Any]:
        """
        Get conversation statistics.
        
        Args:
            conversation_id: Conversation UUID
        
        Returns:
            Dict: Statistics including turn counts and timestamps
        """
        conversation = await self.repo.get_by_id(conversation_id)
        if not conversation:
            return {}
        
        total_turns = await self.repo.count_turns(conversation_id)
        user_turns = await self.repo.count_turns(conversation_id, role="user")
        assistant_turns = await self.repo.count_turns(conversation_id, role="assistant")
        
        return {
            "conversation_id": str(conversation.id),
            "project_id": conversation.project_id,
            "platform": conversation.platform,
            "is_active": conversation.is_active,
            "total_turns": total_turns,
            "user_turns": user_turns,
            "assistant_turns": assistant_turns,
            "created_at": conversation.created_at.isoformat() if conversation.created_at else None,
            "last_message_at": conversation.last_message_at.isoformat() if conversation.last_message_at else None,
        }
    
    async def archive_inactive_conversations(
        self,
        project_id: int,
        inactive_hours: int = 24
    ) -> int:
        """
        Archive conversations that have been inactive for a specified period.
        
        Args:
            project_id: Project ID
            inactive_hours: Hours of inactivity before archiving (default: 24)
        
        Returns:
            int: Number of conversations archived
        """
        cutoff_time = datetime.utcnow() - timedelta(hours=inactive_hours)
        
        # Get active conversations
        conversations = await self.repo.list_by_project(
            project_id=project_id,
            is_active=True
        )
        
        archived_count = 0
        for conversation in conversations:
            # Check if conversation is inactive
            if conversation.last_message_at and conversation.last_message_at < cutoff_time:
                await self.repo.archive_conversation(conversation.id)
                archived_count += 1
        
        if archived_count > 0:
            await self.session.commit()
        
        return archived_count
