"""
WhatsApp Business API platform adapter.

This module is a placeholder for WhatsApp Business API integration.
Implementation is skipped as per user request.

Requirements: 18.3, 18.5

TODO: Implement WhatsApp Business API adapter
- Use WhatsApp Business API
- Implement webhook handling and verification
- Handle message types (text, media)
"""

from typing import Any, Dict, Optional

from .base import PlatformAdapter, PlatformMessage, PlatformResponse


class WhatsAppAdapter(PlatformAdapter):
    """
    WhatsApp Business API adapter (NOT IMPLEMENTED).
    
    This is a placeholder class. Implementation is pending.
    """
    
    def __init__(self, phone_number_id: str, access_token: str, verify_token: str):
        """Initialize WhatsApp adapter (placeholder)."""
        self.phone_number_id = phone_number_id
        self.access_token = access_token
        self.verify_token = verify_token
        raise NotImplementedError("WhatsApp adapter is not yet implemented")
    
    async def send_message(self, response: PlatformResponse) -> bool:
        """Send message (not implemented)."""
        raise NotImplementedError("WhatsApp adapter is not yet implemented")
    
    async def send_typing_action(self, chat_id: str) -> bool:
        """Send typing action (not implemented)."""
        raise NotImplementedError("WhatsApp adapter is not yet implemented")
    
    async def handle_webhook(self, payload: Dict[str, Any]) -> Optional[PlatformMessage]:
        """Handle webhook (not implemented)."""
        raise NotImplementedError("WhatsApp adapter is not yet implemented")
    
    async def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """Verify webhook (not implemented)."""
        raise NotImplementedError("WhatsApp adapter is not yet implemented")
    
    async def check_health(self) -> bool:
        """Check health (not implemented)."""
        raise NotImplementedError("WhatsApp adapter is not yet implemented")
