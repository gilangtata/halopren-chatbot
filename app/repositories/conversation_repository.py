"""
Repository for conversation database operations.

Provides CRUD operations for conversations and conversation turns.
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
from uuid import UUID

from sqlalchemy import select, func, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import Conversation, ConversationTurn


class ConversationRepository:
    """
    Repository for conversation database operations.
    
    Handles all database interactions for conversations and conversation turns.
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.
        
        Args:
            session: Async database session
        """
        self.session = session
    
    async def create_conversation(
        self,
        project_id: int,
        platform: str,
        platform_user_id: str,
        platform_chat_id: Optional[str] = None,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Conversation:
        """
        Create a new conversation.
        
        Args:
            project_id: Project ID
            platform: Platform name ('telegram', 'whatsapp', 'api', 'web')
            platform_user_id: External user ID from platform
            platform_chat_id: Optional chat/channel ID
            title: Optional conversation title
            metadata: Optional metadata dictionary
        
        Returns:
            Conversation: Created conversation
        """
        conversation = Conversation(
            project_id=project_id,
            platform=platform,
            platform_user_id=platform_user_id,
            platform_chat_id=platform_chat_id,
            title=title,
            metadata=metadata or {},
            is_active=True
        )
        
        self.session.add(conversation)
        await self.session.flush()
        
        return conversation
    
    async def get_by_id(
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
        query = select(Conversation).where(Conversation.id == conversation_id)
        
        if load_turns:
            query = query.options(selectinload(Conversation.turns))
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def find_conversation(
        self,
        project_id: int,
        platform: str,
        platform_user_id: str,
        platform_chat_id: Optional[str] = None
    ) -> Optional[Conversation]:
        """
        Find an existing conversation by platform identifiers.
        
        Args:
            project_id: Project ID
            platform: Platform name
            platform_user_id: External user ID
            platform_chat_id: Optional chat/channel ID
        
        Returns:
            Optional[Conversation]: The conversation if found, None otherwise
        """
        conditions = [
            Conversation.project_id == project_id,
            Conversation.platform == platform,
            Conversation.platform_user_id == platform_user_id,
        ]
        
        if platform_chat_id is not None:
            conditions.append(Conversation.platform_chat_id == platform_chat_id)
        else:
            conditions.append(Conversation.platform_chat_id.is_(None))
        
        query = select(Conversation).where(and_(*conditions))
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def list_by_project(
        self,
        project_id: int,
        platform: Optional[str] = None,
        is_active: Optional[bool] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None
    ) -> List[Conversation]:
        """
        List conversations for a project.
        
        Args:
            project_id: Project ID
            platform: Optional platform filter
            is_active: Optional active status filter
            limit: Maximum number of conversations to return
            offset: Number of conversations to skip
        
        Returns:
            List[Conversation]: List of conversations
        """
        query = select(Conversation).where(Conversation.project_id == project_id)
        
        if platform is not None:
            query = query.where(Conversation.platform == platform)
        
        if is_active is not None:
            query = query.where(Conversation.is_active == is_active)
        
        query = query.order_by(desc(Conversation.last_message_at))
        
        if limit is not None:
            query = query.limit(limit)
        if offset is not None:
            query = query.offset(offset)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def update_conversation(
        self,
        conversation_id: UUID,
        update_data: Dict[str, Any]
    ) -> Optional[Conversation]:
        """
        Update a conversation.
        
        Args:
            conversation_id: Conversation UUID
            update_data: Dictionary of fields to update
        
        Returns:
            Optional[Conversation]: Updated conversation if found, None otherwise
        """
        conversation = await self.get_by_id(conversation_id)
        if not conversation:
            return None
        
        for key, value in update_data.items():
            if hasattr(conversation, key):
                setattr(conversation, key, value)
        
        await self.session.flush()
        return conversation
    
    async def update_last_message_at(
        self,
        conversation_id: UUID,
        timestamp: Optional[datetime] = None
    ) -> Optional[Conversation]:
        """
        Update the last_message_at timestamp.
        
        Args:
            conversation_id: Conversation UUID
            timestamp: Timestamp to set (defaults to now)
        
        Returns:
            Optional[Conversation]: Updated conversation if found, None otherwise
        """
        if timestamp is None:
            timestamp = datetime.utcnow()
        
        return await self.update_conversation(
            conversation_id,
            {"last_message_at": timestamp}
        )
    
    async def archive_conversation(
        self,
        conversation_id: UUID
    ) -> Optional[Conversation]:
        """
        Archive a conversation by setting is_active to False.
        
        Args:
            conversation_id: Conversation UUID
        
        Returns:
            Optional[Conversation]: Updated conversation if found, None otherwise
        """
        return await self.update_conversation(
            conversation_id,
            {"is_active": False}
        )
    
    async def delete_conversation(self, conversation_id: UUID) -> bool:
        """
        Delete a conversation and all its turns.
        
        Args:
            conversation_id: Conversation UUID
        
        Returns:
            bool: True if deleted, False if not found
        """
        conversation = await self.get_by_id(conversation_id)
        if not conversation:
            return False
        
        await self.session.delete(conversation)
        await self.session.flush()
        return True
    
    # Conversation Turn operations
    
    async def create_turn(
        self,
        conversation_id: UUID,
        role: str,
        content: str,
        context_used: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ConversationTurn:
        """
        Create a new conversation turn.
        
        Args:
            conversation_id: Conversation UUID
            role: Role ('user' or 'assistant')
            content: Message content
            context_used: Optional list of retrieved chunks/sources
            metadata: Optional metadata dictionary
        
        Returns:
            ConversationTurn: Created turn
        """
        turn = ConversationTurn(
            conversation_id=conversation_id,
            role=role,
            content=content,
            context_used=context_used,
            metadata=metadata or {}
        )
        
        self.session.add(turn)
        await self.session.flush()
        
        return turn
    
    async def get_turns(
        self,
        conversation_id: UUID,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        role: Optional[str] = None
    ) -> List[ConversationTurn]:
        """
        Get conversation turns.
        
        Args:
            conversation_id: Conversation UUID
            limit: Maximum number of turns to return
            offset: Number of turns to skip
            role: Optional role filter ('user' or 'assistant')
        
        Returns:
            List[ConversationTurn]: List of turns ordered by created_at DESC
        """
        query = select(ConversationTurn).where(
            ConversationTurn.conversation_id == conversation_id
        )
        
        if role is not None:
            query = query.where(ConversationTurn.role == role)
        
        query = query.order_by(desc(ConversationTurn.created_at))
        
        if limit is not None:
            query = query.limit(limit)
        if offset is not None:
            query = query.offset(offset)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def count_turns(
        self,
        conversation_id: UUID,
        role: Optional[str] = None
    ) -> int:
        """
        Count turns in a conversation.
        
        Args:
            conversation_id: Conversation UUID
            role: Optional role filter
        
        Returns:
            int: Number of turns
        """
        query = select(func.count(ConversationTurn.id)).where(
            ConversationTurn.conversation_id == conversation_id
        )
        
        if role is not None:
            query = query.where(ConversationTurn.role == role)
        
        result = await self.session.execute(query)
        return result.scalar() or 0
    
    async def delete_turns(
        self,
        conversation_id: UUID,
        keep_last_n: int = 0
    ) -> int:
        """
        Delete conversation turns, optionally keeping the last N turns.
        
        Args:
            conversation_id: Conversation UUID
            keep_last_n: Number of most recent turns to keep
        
        Returns:
            int: Number of turns deleted
        """
        if keep_last_n > 0:
            # Get IDs of turns to keep
            keep_query = select(ConversationTurn.id).where(
                ConversationTurn.conversation_id == conversation_id
            ).order_by(desc(ConversationTurn.created_at)).limit(keep_last_n)
            
            keep_result = await self.session.execute(keep_query)
            keep_ids = [turn_id for turn_id in keep_result.scalars().all()]
            
            # Delete turns not in keep list
            delete_query = select(ConversationTurn).where(
                and_(
                    ConversationTurn.conversation_id == conversation_id,
                    ConversationTurn.id.notin_(keep_ids)
                )
            )
        else:
            # Delete all turns
            delete_query = select(ConversationTurn).where(
                ConversationTurn.conversation_id == conversation_id
            )
        
        result = await self.session.execute(delete_query)
        turns_to_delete = result.scalars().all()
        
        count = len(turns_to_delete)
        for turn in turns_to_delete:
            await self.session.delete(turn)
        
        await self.session.flush()
        return count
    
    async def get_turn_by_id(self, turn_id: int) -> Optional[ConversationTurn]:
        """
        Get a conversation turn by ID.
        
        Args:
            turn_id: Turn ID
        
        Returns:
            Optional[ConversationTurn]: The turn if found, None otherwise
        """
        result = await self.session.execute(
            select(ConversationTurn).where(ConversationTurn.id == turn_id)
        )
        return result.scalar_one_or_none()
