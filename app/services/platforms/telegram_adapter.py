"""
Telegram Bot platform adapter.

This module implements the PlatformAdapter interface for Telegram Bot API.
It handles webhook processing, message sending, and typing indicators.

Requirements: 18.2, 18.5
"""

import hashlib
import hmac
import logging
from datetime import datetime
from typing import Any, Dict, Optional

import httpx

from app.core.errors import PlatformError
from .base import PlatformAdapter, PlatformMessage, PlatformResponse

logger = logging.getLogger(__name__)


class TelegramAdapter(PlatformAdapter):
    """
    Telegram Bot API adapter.
    
    This adapter integrates with Telegram's Bot API to send and receive messages.
    It uses the HTTP API directly (via httpx) rather than the python-telegram-bot
    library to minimize dependencies and maintain simplicity.
    
    Configuration:
    -------------
    Required environment variables:
    - TELEGRAM_BOT_TOKEN: Bot token from @BotFather
    - TELEGRAM_WEBHOOK_SECRET: Secret token for webhook verification (optional but recommended)
    
    Setup Instructions:
    ------------------
    1. Create a bot via @BotFather on Telegram
    2. Get the bot token
    3. Set webhook URL: https://api.telegram.org/bot<TOKEN>/setWebhook?url=<YOUR_WEBHOOK_URL>
    4. Configure secret token for webhook verification
    
    Example:
    -------
    ```python
    adapter = TelegramAdapter(
        bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
        webhook_secret="my-secret-token"
    )
    
    # In webhook endpoint
    message = await adapter.handle_webhook(payload)
    if message:
        response = PlatformResponse(
            text="Hello from RAG bot!",
            chat_id=message.platform_chat_id,
            parse_mode="Markdown"
        )
        await adapter.send_message(response)
    ```
    """
    
    def __init__(self, bot_token: str, webhook_secret: Optional[str] = None):
        """
        Initialize Telegram adapter.
        
        Args:
            bot_token: Bot token from @BotFather
            webhook_secret: Secret token for webhook verification
        """
        self.bot_token = bot_token
        self.webhook_secret = webhook_secret
        self.api_base_url = f"https://api.telegram.org/bot{bot_token}"
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def send_message(self, response: PlatformResponse) -> bool:
        """
        Send a message via Telegram Bot API.
        
        Supports:
        - Plain text messages
        - Markdown formatting
        - HTML formatting
        - Reply to specific messages
        
        Args:
            response: The response to send
        
        Returns:
            bool: True if message was sent successfully
        
        Raises:
            PlatformError: If Telegram API returns an error
        """
        try:
            payload = {
                "chat_id": response.chat_id,
                "text": response.text,
            }
            
            # Add parse mode if specified
            if response.parse_mode:
                payload["parse_mode"] = response.parse_mode
            
            # Add reply_to_message_id if specified
            if response.reply_to_message_id:
                payload["reply_to_message_id"] = response.reply_to_message_id
            
            # Add any additional metadata
            if response.metadata:
                payload.update(response.metadata)
            
            # Send message via Telegram API
            api_response = await self.client.post(
                f"{self.api_base_url}/sendMessage",
                json=payload
            )
            
            if api_response.status_code != 200:
                error_data = api_response.json()
                logger.error(
                    f"Telegram API error: {error_data.get('description', 'Unknown error')}"
                )
                raise PlatformError(
                    f"Failed to send Telegram message: {error_data.get('description')}"
                )
            
            result = api_response.json()
            if not result.get("ok"):
                raise PlatformError(
                    f"Telegram API returned ok=false: {result.get('description')}"
                )
            
            logger.info(f"Message sent successfully to Telegram chat {response.chat_id}")
            return True
            
        except httpx.HTTPError as e:
            logger.error(f"HTTP error sending Telegram message: {e}")
            raise PlatformError(f"HTTP error sending Telegram message: {e}")
        except Exception as e:
            logger.error(f"Unexpected error sending Telegram message: {e}")
            raise PlatformError(f"Unexpected error sending Telegram message: {e}")
    
    async def send_typing_action(self, chat_id: str) -> bool:
        """
        Send typing indicator to show bot is processing.
        
        The typing indicator lasts for 5 seconds or until a message is sent.
        For longer processing, call this method periodically.
        
        Args:
            chat_id: The chat ID to send typing indicator to
        
        Returns:
            bool: True if typing action was sent successfully
        """
        try:
            payload = {
                "chat_id": chat_id,
                "action": "typing"
            }
            
            api_response = await self.client.post(
                f"{self.api_base_url}/sendChatAction",
                json=payload
            )
            
            if api_response.status_code != 200:
                logger.warning(f"Failed to send typing action: {api_response.text}")
                return False
            
            result = api_response.json()
            return result.get("ok", False)
            
        except Exception as e:
            logger.warning(f"Error sending typing action: {e}")
            return False
    
    async def handle_webhook(self, payload: Dict[str, Any]) -> Optional[PlatformMessage]:
        """
        Process incoming webhook from Telegram.
        
        Telegram webhook structure:
        {
            "update_id": 123456789,
            "message": {
                "message_id": 123,
                "from": {
                    "id": 987654321,
                    "first_name": "John",
                    "username": "johndoe"
                },
                "chat": {
                    "id": 987654321,
                    "type": "private"
                },
                "date": 1234567890,
                "text": "Hello bot!"
            }
        }
        
        Args:
            payload: Raw webhook payload from Telegram
        
        Returns:
            PlatformMessage if payload contains a text message
            None for non-message updates or non-text messages
        """
        try:
            # Check if this is a message update
            if "message" not in payload:
                logger.debug("Webhook payload does not contain a message")
                return None
            
            message_data = payload["message"]
            
            # Only process text messages
            if "text" not in message_data:
                logger.debug("Message does not contain text, ignoring")
                return None
            
            # Extract message information
            user_data = message_data.get("from", {})
            chat_data = message_data.get("chat", {})
            
            platform_message = PlatformMessage(
                platform="telegram",
                platform_user_id=str(user_data.get("id")),
                platform_chat_id=str(chat_data.get("id")),
                text=message_data.get("text"),
                message_id=str(message_data.get("message_id")),
                timestamp=datetime.fromtimestamp(message_data.get("date", 0)),
                user_name=user_data.get("first_name") or user_data.get("username"),
                metadata={
                    "username": user_data.get("username"),
                    "chat_type": chat_data.get("type"),
                    "update_id": payload.get("update_id")
                }
            )
            
            logger.info(
                f"Received Telegram message from user {platform_message.platform_user_id}: "
                f"{platform_message.text[:50]}..."
            )
            
            return platform_message
            
        except Exception as e:
            logger.error(f"Error processing Telegram webhook: {e}")
            raise PlatformError(f"Failed to process Telegram webhook: {e}")
    
    async def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """
        Verify Telegram webhook authenticity.
        
        Telegram provides a secret token that can be set when configuring the webhook.
        The token is sent in the X-Telegram-Bot-Api-Secret-Token header.
        
        Args:
            payload: The webhook payload (not used for Telegram verification)
            signature: The secret token from X-Telegram-Bot-Api-Secret-Token header
        
        Returns:
            bool: True if webhook is verified
        """
        # If no webhook secret is configured, skip verification
        # (not recommended for production)
        if not self.webhook_secret:
            logger.warning(
                "Telegram webhook secret not configured, skipping verification. "
                "This is not recommended for production!"
            )
            return True
        
        # Verify the secret token matches
        if signature != self.webhook_secret:
            logger.warning("Telegram webhook verification failed: invalid secret token")
            return False
        
        return True
    
    async def check_health(self) -> bool:
        """
        Check if Telegram bot is properly configured and operational.
        
        This calls the getMe API endpoint to verify:
        - Bot token is valid
        - Telegram API is reachable
        - Bot is active
        
        Returns:
            bool: True if bot is healthy
        """
        try:
            api_response = await self.client.get(
                f"{self.api_base_url}/getMe"
            )
            
            if api_response.status_code != 200:
                logger.error(f"Telegram health check failed: HTTP {api_response.status_code}")
                return False
            
            result = api_response.json()
            if not result.get("ok"):
                logger.error(f"Telegram health check failed: {result.get('description')}")
                return False
            
            bot_info = result.get("result", {})
            logger.info(
                f"Telegram bot healthy: @{bot_info.get('username')} "
                f"({bot_info.get('first_name')})"
            )
            return True
            
        except Exception as e:
            logger.error(f"Telegram health check error: {e}")
            return False
    
    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()
    
    def __del__(self):
        """Cleanup on deletion."""
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(self.client.aclose())
        except Exception:
            pass
