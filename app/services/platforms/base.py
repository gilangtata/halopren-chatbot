"""
Abstract base class for platform adapters.

This module defines the interface that all messaging platform adapters must implement.
Platform adapters enable the RAG system to integrate with various messaging platforms
like Telegram, WhatsApp, Slack, etc.

Requirements: 18.1, 18.8, 1.2
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional
from datetime import datetime


@dataclass
class PlatformMessage:
    """
    Represents an incoming message from a messaging platform.
    
    This is a normalized message format that all platform adapters
    should convert their platform-specific messages into.
    """
    platform: str  # e.g., "telegram", "whatsapp", "slack"
    platform_user_id: str  # Unique user ID on the platform
    platform_chat_id: str  # Chat/conversation ID on the platform
    text: str  # Message text content
    message_id: str  # Platform-specific message ID
    timestamp: datetime
    user_name: Optional[str] = None  # Display name of the user
    metadata: Optional[Dict[str, Any]] = None  # Platform-specific metadata


@dataclass
class PlatformResponse:
    """
    Represents a response to be sent to a messaging platform.
    
    Platform adapters convert this normalized format into
    platform-specific API calls.
    """
    text: str  # Response text to send
    chat_id: str  # Where to send the response
    reply_to_message_id: Optional[str] = None  # Message to reply to
    parse_mode: Optional[str] = None  # e.g., "Markdown", "HTML"
    metadata: Optional[Dict[str, Any]] = None  # Platform-specific options


class PlatformAdapter(ABC):
    """
    Abstract base class for messaging platform integrations.
    
    All platform adapters (Telegram, WhatsApp, etc.) must implement this interface.
    This ensures consistent behavior across different messaging platforms.
    
    Extension Point:
    ---------------
    Developers can create custom platform adapters by:
    1. Subclassing PlatformAdapter
    2. Implementing all abstract methods
    3. Registering the adapter in the platform factory
    
    Example:
    --------
    ```python
    class SlackAdapter(PlatformAdapter):
        def __init__(self, bot_token: str, signing_secret: str):
            self.bot_token = bot_token
            self.signing_secret = signing_secret
            self.client = WebClient(token=bot_token)
        
        async def send_message(self, response: PlatformResponse) -> bool:
            result = await self.client.chat_postMessage(
                channel=response.chat_id,
                text=response.text
            )
            return result["ok"]
        
        # ... implement other methods
    ```
    """
    
    @abstractmethod
    async def send_message(self, response: PlatformResponse) -> bool:
        """
        Send a message to the platform.
        
        Args:
            response: The response to send, containing text and metadata
        
        Returns:
            bool: True if message was sent successfully, False otherwise
        
        Raises:
            PlatformError: If sending fails due to platform API issues
        
        Example:
            response = PlatformResponse(
                text="Hello! How can I help you?",
                chat_id="123456789",
                parse_mode="Markdown"
            )
            success = await adapter.send_message(response)
        """
        pass
    
    @abstractmethod
    async def send_typing_action(self, chat_id: str) -> bool:
        """
        Send a typing indicator to show the bot is processing.
        
        This provides better UX by showing users that their message
        is being processed. Most platforms support this feature.
        
        Args:
            chat_id: The chat/conversation ID to send typing indicator to
        
        Returns:
            bool: True if typing action was sent successfully
        
        Example:
            await adapter.send_typing_action("123456789")
            # User sees "Bot is typing..."
            response = await generate_response(message)
            await adapter.send_message(response)
        """
        pass
    
    @abstractmethod
    async def handle_webhook(self, payload: Dict[str, Any]) -> Optional[PlatformMessage]:
        """
        Process incoming webhook payload from the platform.
        
        This method should:
        1. Validate the webhook payload (signature, format)
        2. Extract message information
        3. Convert to normalized PlatformMessage format
        4. Return None for non-message events (e.g., status updates)
        
        Args:
            payload: Raw webhook payload from the platform
        
        Returns:
            PlatformMessage if the payload contains a user message
            None if the payload is not a message or should be ignored
        
        Raises:
            PlatformError: If webhook validation fails
        
        Example:
            # In webhook endpoint
            payload = await request.json()
            message = await adapter.handle_webhook(payload)
            if message:
                response = await process_message(message)
                await adapter.send_message(response)
        """
        pass
    
    @abstractmethod
    async def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """
        Verify that a webhook request is authentic.
        
        Most platforms provide a signature or token to verify that
        webhook requests are genuinely from the platform and not
        from malicious actors.
        
        Args:
            payload: The webhook payload
            signature: The signature/token from the webhook headers
        
        Returns:
            bool: True if webhook is verified as authentic
        
        Example:
            signature = request.headers.get("X-Platform-Signature")
            if not await adapter.verify_webhook(payload, signature):
                raise HTTPException(status_code=401, detail="Invalid signature")
        """
        pass
    
    @abstractmethod
    async def check_health(self) -> bool:
        """
        Check if the platform adapter is properly configured and operational.
        
        This should verify:
        - API credentials are valid
        - Platform API is reachable
        - Bot/app is properly configured
        
        Returns:
            bool: True if adapter is healthy and operational
        
        Example:
            if not await adapter.check_health():
                logger.error("Platform adapter is not healthy")
                # Alert monitoring system
        """
        pass
    
    def get_platform_name(self) -> str:
        """
        Get the name of this platform.
        
        Returns:
            str: Platform name (e.g., "telegram", "whatsapp")
        """
        return self.__class__.__name__.replace("Adapter", "").lower()
