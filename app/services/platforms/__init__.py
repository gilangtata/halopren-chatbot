"""Platform adapter services for messaging integrations."""

from .base import PlatformAdapter, PlatformMessage, PlatformResponse
from .telegram_adapter import TelegramAdapter
from .message_handler import MessageHandler, get_message_handler
from .factory import (
    PlatformAdapterFactory,
    create_telegram_adapter,
    get_adapter_for_project
)

__all__ = [
    "PlatformAdapter",
    "PlatformMessage",
    "PlatformResponse",
    "TelegramAdapter",
    "MessageHandler",
    "get_message_handler",
    "PlatformAdapterFactory",
    "create_telegram_adapter",
    "get_adapter_for_project",
]
