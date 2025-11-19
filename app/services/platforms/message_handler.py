"""
Unified message handler for platform integrations.

This module provides a centralized handler that processes messages from
various messaging platforms (Telegram, WhatsApp, etc.) and routes them
through the RAG generation pipeline.

Requirements: 18.4
"""

import logging
from typing import Dict, Any, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.conversation_service import ConversationService
from app.services.generation_service import GenerationService
from app.services.llm.base import LLMService
from app.services.retrieval_service import VectorRetrievalService
from app.core.errors import PlatformError
from .base import PlatformAdapter, PlatformMessage, PlatformResponse

logger = logging.getLogger(__name__)


class MessageHandler:
    """
    Unified message handler for all messaging platforms.
    
    This class orchestrates the complete flow from receiving a platform message
    to generating and sending a response:
    
    1. Receive normalized PlatformMessage from adapter
    2. Get or create conversation context
    3. Send typing indicator
    4. Generate RAG response
    5. Send response back through adapter
    6. Handle errors gracefully
    
    The handler is platform-agnostic and works with any PlatformAdapter
    implementation.
    
    Example Usage:
    -------------
    ```python
    # Initialize handler
    handler = MessageHandler(
        session=db_session,
        llm_service=llm_service,
        retrieval_service=retrieval_service
    )
    
    # In webhook endpoint
    telegram_adapter = TelegramAdapter(bot_token="...")
    message = await telegram_adapter.handle_webhook(payload)
    
    if message:
        await handler.handle_message(
            message=message,
            adapter=telegram_adapter,
            project_id=1
        )
    ```
    """
    
    def __init__(
        self,
        session: AsyncSession,
        llm_service: LLMService,
        retrieval_service: Optional[VectorRetrievalService] = None,
        conversation_service: Optional[ConversationService] = None,
        generation_service: Optional[GenerationService] = None
    ):
        """
        Initialize message handler.
        
        Args:
            session: Database session
            llm_service: LLM service for generation
            retrieval_service: Optional retrieval service (creates default if not provided)
            conversation_service: Optional conversation service (creates default if not provided)
            generation_service: Optional generation service (creates default if not provided)
        """
        self.session = session
        self.llm_service = llm_service
        
        # Initialize services
        self.conversation_service = conversation_service or ConversationService(session)
        self.retrieval_service = retrieval_service or VectorRetrievalService(session)
        self.generation_service = generation_service or GenerationService(
            session=session,
            llm_service=llm_service,
            retrieval_service=self.retrieval_service,
            conversation_service=self.conversation_service
        )
        
        self.logger = logging.getLogger(__name__)
    
    async def handle_message(
        self,
        message: PlatformMessage,
        adapter: PlatformAdapter,
        project_id: int,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        temperature: float = 0.7,
        send_typing: bool = True
    ) -> bool:
        """
        Handle an incoming message from a platform.
        
        This is the main entry point for processing platform messages.
        It orchestrates the complete flow from message receipt to response.
        
        Args:
            message: Normalized platform message
            adapter: Platform adapter to send response through
            project_id: Project ID for context and documents
            top_k: Number of chunks to retrieve for RAG
            similarity_threshold: Minimum similarity for retrieval
            temperature: LLM temperature for generation
            send_typing: Whether to send typing indicator
        
        Returns:
            bool: True if message was handled successfully
        
        Example:
            >>> success = await handler.handle_message(
            ...     message=platform_message,
            ...     adapter=telegram_adapter,
            ...     project_id=1
            ... )
        """
        try:
            self.logger.info(
                f"Handling message from {message.platform} user {message.platform_user_id}: "
                f"{message.text[:50]}..."
            )
            
            # Step 1: Get or create conversation
            conversation = await self.conversation_service.get_or_create_conversation(
                project_id=project_id,
                platform=message.platform,
                platform_user_id=message.platform_user_id,
                platform_chat_id=message.platform_chat_id,
                title=f"{message.platform.title()} conversation with {message.user_name or message.platform_user_id}",
                metadata={
                    "user_name": message.user_name,
                    "first_message_at": message.timestamp.isoformat()
                }
            )
            
            self.logger.debug(f"Using conversation {conversation.id}")
            
            # Step 2: Send typing indicator
            if send_typing:
                try:
                    await adapter.send_typing_action(message.platform_chat_id)
                except Exception as e:
                    self.logger.warning(f"Failed to send typing indicator: {e}")
            
            # Step 3: Generate RAG response
            self.logger.debug("Generating RAG response")
            rag_response = await self.generation_service.generate_rag_response(
                query=message.text,
                project_id=project_id,
                conversation_id=conversation.id,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                temperature=temperature,
                save_conversation=True
            )
            
            # Step 4: Format response for platform
            platform_response = PlatformResponse(
                text=rag_response.text,
                chat_id=message.platform_chat_id,
                reply_to_message_id=message.message_id,
                parse_mode="Markdown",  # Most platforms support Markdown
                metadata={
                    "sources_count": len(rag_response.sources),
                    "conversation_id": str(conversation.id)
                }
            )
            
            # Step 5: Send response through adapter
            self.logger.debug("Sending response through platform adapter")
            success = await adapter.send_message(platform_response)
            
            if success:
                self.logger.info(
                    f"Successfully handled message from {message.platform} "
                    f"user {message.platform_user_id}"
                )
            else:
                self.logger.warning(
                    f"Failed to send response to {message.platform} "
                    f"user {message.platform_user_id}"
                )
            
            return success
            
        except Exception as e:
            self.logger.error(
                f"Error handling message from {message.platform} "
                f"user {message.platform_user_id}: {e}",
                exc_info=True
            )
            
            # Try to send error message to user
            await self._send_error_message(
                adapter=adapter,
                chat_id=message.platform_chat_id,
                message_id=message.message_id
            )
            
            return False
    
    async def handle_message_streaming(
        self,
        message: PlatformMessage,
        adapter: PlatformAdapter,
        project_id: int,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        temperature: float = 0.7,
        send_typing: bool = True,
        chunk_size: int = 50
    ) -> bool:
        """
        Handle message with streaming response.
        
        This method streams the response token by token, which provides
        better UX for long responses. However, not all platforms support
        message editing, so this may send multiple messages.
        
        Args:
            message: Normalized platform message
            adapter: Platform adapter to send response through
            project_id: Project ID for context and documents
            top_k: Number of chunks to retrieve for RAG
            similarity_threshold: Minimum similarity for retrieval
            temperature: LLM temperature for generation
            send_typing: Whether to send typing indicator
            chunk_size: Number of tokens to accumulate before sending
        
        Returns:
            bool: True if message was handled successfully
        
        Note:
            This is an advanced feature. Most platforms work better with
            the non-streaming handle_message() method.
        """
        try:
            self.logger.info(
                f"Handling message with streaming from {message.platform} "
                f"user {message.platform_user_id}"
            )
            
            # Step 1: Get or create conversation
            conversation = await self.conversation_service.get_or_create_conversation(
                project_id=project_id,
                platform=message.platform,
                platform_user_id=message.platform_user_id,
                platform_chat_id=message.platform_chat_id
            )
            
            # Step 2: Send typing indicator
            if send_typing:
                try:
                    await adapter.send_typing_action(message.platform_chat_id)
                except Exception as e:
                    self.logger.warning(f"Failed to send typing indicator: {e}")
            
            # Step 3: Stream RAG response
            full_response = ""
            token_buffer = ""
            
            async for token in self.generation_service.stream_rag_response(
                query=message.text,
                project_id=project_id,
                conversation_id=conversation.id,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                temperature=temperature,
                save_conversation=True
            ):
                token_buffer += token
                full_response += token
                
                # Send chunks periodically (optional, platform-dependent)
                if len(token_buffer) >= chunk_size:
                    # Most platforms don't support live message editing
                    # So we just accumulate the full response
                    token_buffer = ""
            
            # Step 4: Send complete response
            platform_response = PlatformResponse(
                text=full_response,
                chat_id=message.platform_chat_id,
                reply_to_message_id=message.message_id,
                parse_mode="Markdown"
            )
            
            success = await adapter.send_message(platform_response)
            
            if success:
                self.logger.info(
                    f"Successfully handled streaming message from {message.platform}"
                )
            
            return success
            
        except Exception as e:
            self.logger.error(
                f"Error handling streaming message: {e}",
                exc_info=True
            )
            
            await self._send_error_message(
                adapter=adapter,
                chat_id=message.platform_chat_id,
                message_id=message.message_id
            )
            
            return False
    
    async def _send_error_message(
        self,
        adapter: PlatformAdapter,
        chat_id: str,
        message_id: Optional[str] = None
    ) -> bool:
        """
        Send a fallback error message to the user.
        
        Args:
            adapter: Platform adapter
            chat_id: Chat ID to send to
            message_id: Optional message ID to reply to
        
        Returns:
            bool: True if error message was sent
        """
        try:
            error_response = PlatformResponse(
                text=(
                    "I apologize, but I encountered an error while processing your message. "
                    "Please try again in a moment."
                ),
                chat_id=chat_id,
                reply_to_message_id=message_id
            )
            
            return await adapter.send_message(error_response)
            
        except Exception as e:
            self.logger.error(f"Failed to send error message: {e}")
            return False
    
    async def handle_command(
        self,
        message: PlatformMessage,
        adapter: PlatformAdapter,
        project_id: int
    ) -> bool:
        """
        Handle special commands (e.g., /start, /help, /clear).
        
        This method can be extended to support platform-specific commands.
        
        Args:
            message: Platform message containing command
            adapter: Platform adapter
            project_id: Project ID
        
        Returns:
            bool: True if command was handled
        
        Example Commands:
            /start - Welcome message
            /help - Help information
            /clear - Clear conversation history
            /status - Show conversation stats
        """
        command = message.text.strip().lower()
        
        try:
            if command == "/start":
                response_text = (
                    "👋 Welcome! I'm your AI assistant powered by RAG technology.\n\n"
                    "Ask me anything about the documents in my knowledge base, "
                    "and I'll provide accurate answers with source references.\n\n"
                    "Commands:\n"
                    "/help - Show this help message\n"
                    "/clear - Clear conversation history\n"
                    "/status - Show conversation statistics"
                )
            
            elif command == "/help":
                response_text = (
                    "🤖 How to use this bot:\n\n"
                    "Simply send me your questions, and I'll search through my knowledge base "
                    "to provide accurate answers.\n\n"
                    "Available commands:\n"
                    "/start - Welcome message\n"
                    "/clear - Clear conversation history\n"
                    "/status - Show conversation statistics"
                )
            
            elif command == "/clear":
                # Get conversation
                conversation = await self.conversation_service.get_or_create_conversation(
                    project_id=project_id,
                    platform=message.platform,
                    platform_user_id=message.platform_user_id,
                    platform_chat_id=message.platform_chat_id
                )
                
                # Clear history
                deleted_count = await self.conversation_service.clear_history(
                    conversation_id=conversation.id
                )
                
                response_text = (
                    f"✅ Conversation history cleared!\n"
                    f"Removed {deleted_count} messages."
                )
            
            elif command == "/status":
                # Get conversation
                conversation = await self.conversation_service.get_or_create_conversation(
                    project_id=project_id,
                    platform=message.platform,
                    platform_user_id=message.platform_user_id,
                    platform_chat_id=message.platform_chat_id
                )
                
                # Get stats
                stats = await self.conversation_service.get_conversation_stats(
                    conversation_id=conversation.id
                )
                
                response_text = (
                    f"📊 Conversation Statistics:\n\n"
                    f"Total messages: {stats.get('total_turns', 0)}\n"
                    f"Your messages: {stats.get('user_turns', 0)}\n"
                    f"My responses: {stats.get('assistant_turns', 0)}\n"
                    f"Started: {stats.get('created_at', 'Unknown')}\n"
                    f"Last message: {stats.get('last_message_at', 'Unknown')}"
                )
            
            else:
                # Unknown command
                return False
            
            # Send response
            platform_response = PlatformResponse(
                text=response_text,
                chat_id=message.platform_chat_id,
                reply_to_message_id=message.message_id
            )
            
            return await adapter.send_message(platform_response)
            
        except Exception as e:
            self.logger.error(f"Error handling command {command}: {e}")
            return False
    
    def is_command(self, message: PlatformMessage) -> bool:
        """
        Check if message is a command.
        
        Args:
            message: Platform message
        
        Returns:
            bool: True if message starts with /
        """
        return message.text.strip().startswith("/")


# Factory function for dependency injection
def get_message_handler(
    session: AsyncSession,
    llm_service: LLMService,
    retrieval_service: Optional[VectorRetrievalService] = None,
    conversation_service: Optional[ConversationService] = None,
    generation_service: Optional[GenerationService] = None
) -> MessageHandler:
    """
    Create a message handler instance.
    
    Args:
        session: Database session
        llm_service: LLM service
        retrieval_service: Optional retrieval service
        conversation_service: Optional conversation service
        generation_service: Optional generation service
    
    Returns:
        MessageHandler instance
    """
    return MessageHandler(
        session=session,
        llm_service=llm_service,
        retrieval_service=retrieval_service,
        conversation_service=conversation_service,
        generation_service=generation_service
    )
