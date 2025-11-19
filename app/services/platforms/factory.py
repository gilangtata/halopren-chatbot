"""
Platform adapter factory.

Provides factory functions for creating platform adapters based on
configuration and platform type.
"""

import logging
from typing import Optional, Dict, Any

from app.core.config import settings
from app.core.errors import PlatformError
from .base import PlatformAdapter
from .telegram_adapter import TelegramAdapter

logger = logging.getLogger(__name__)


class PlatformAdapterFactory:
    """
    Factory for creating platform adapters.
    
    This factory simplifies adapter creation and allows for
    centralized configuration management.
    
    Example:
        >>> factory = PlatformAdapterFactory()
        >>> telegram = factory.create_adapter("telegram", project_config)
        >>> whatsapp = factory.create_adapter("whatsapp", project_config)
    """
    
    # Registry of available adapters
    _adapters: Dict[str, type] = {
        "telegram": TelegramAdapter,
        # "whatsapp": WhatsAppAdapter,  # To be implemented
        # "slack": SlackAdapter,  # Extension point
    }
    
    @classmethod
    def register_adapter(cls, platform: str, adapter_class: type):
        """
        Register a custom platform adapter.
        
        This allows developers to add custom platform integrations
        without modifying the core code.
        
        Args:
            platform: Platform name (e.g., "slack", "discord")
            adapter_class: Adapter class implementing PlatformAdapter
        
        Example:
            >>> class DiscordAdapter(PlatformAdapter):
            ...     # Implementation
            ...     pass
            >>> 
            >>> PlatformAdapterFactory.register_adapter("discord", DiscordAdapter)
        """
        if not issubclass(adapter_class, PlatformAdapter):
            raise ValueError(
                f"Adapter class must inherit from PlatformAdapter, "
                f"got {adapter_class.__name__}"
            )
        
        cls._adapters[platform.lower()] = adapter_class
        logger.info(f"Registered platform adapter: {platform}")
    
    @classmethod
    def create_adapter(
        cls,
        platform: str,
        config: Dict[str, Any]
    ) -> PlatformAdapter:
        """
        Create a platform adapter instance.
        
        Args:
            platform: Platform name (e.g., "telegram", "whatsapp")
            config: Configuration dictionary for the adapter
        
        Returns:
            PlatformAdapter instance
        
        Raises:
            PlatformError: If platform is not supported or config is invalid
        
        Example:
            >>> config = {
            ...     "bot_token": "123456:ABC-DEF...",
            ...     "webhook_secret": "my-secret"
            ... }
            >>> adapter = PlatformAdapterFactory.create_adapter("telegram", config)
        """
        platform_lower = platform.lower()
        
        if platform_lower not in cls._adapters:
            raise PlatformError(
                f"Unsupported platform: {platform}. "
                f"Available platforms: {', '.join(cls._adapters.keys())}"
            )
        
        adapter_class = cls._adapters[platform_lower]
        
        try:
            # Create adapter instance with config
            adapter = cls._instantiate_adapter(adapter_class, config)
            logger.info(f"Created {platform} adapter")
            return adapter
            
        except Exception as e:
            logger.error(f"Failed to create {platform} adapter: {e}")
            raise PlatformError(f"Failed to create {platform} adapter: {e}")
    
    @classmethod
    def _instantiate_adapter(
        cls,
        adapter_class: type,
        config: Dict[str, Any]
    ) -> PlatformAdapter:
        """
        Instantiate adapter with platform-specific configuration.
        
        Args:
            adapter_class: Adapter class to instantiate
            config: Configuration dictionary
        
        Returns:
            PlatformAdapter instance
        """
        # Telegram adapter
        if adapter_class == TelegramAdapter:
            return TelegramAdapter(
                bot_token=config.get("bot_token"),
                webhook_secret=config.get("webhook_secret")
            )
        
        # WhatsApp adapter (to be implemented)
        # elif adapter_class == WhatsAppAdapter:
        #     return WhatsAppAdapter(
        #         phone_number_id=config.get("phone_number_id"),
        #         access_token=config.get("access_token"),
        #         verify_token=config.get("verify_token")
        #     )
        
        # Generic instantiation for custom adapters
        else:
            return adapter_class(**config)
    
    @classmethod
    def get_available_platforms(cls) -> list[str]:
        """
        Get list of available platform names.
        
        Returns:
            List of platform names
        """
        return list(cls._adapters.keys())
    
    @classmethod
    def is_platform_supported(cls, platform: str) -> bool:
        """
        Check if a platform is supported.
        
        Args:
            platform: Platform name
        
        Returns:
            bool: True if platform is supported
        """
        return platform.lower() in cls._adapters


def create_telegram_adapter(
    bot_token: Optional[str] = None,
    webhook_secret: Optional[str] = None
) -> TelegramAdapter:
    """
    Create a Telegram adapter with optional configuration.
    
    If parameters are not provided, attempts to load from settings.
    
    Args:
        bot_token: Telegram bot token
        webhook_secret: Webhook verification secret
    
    Returns:
        TelegramAdapter instance
    
    Example:
        >>> adapter = create_telegram_adapter()
        >>> # or
        >>> adapter = create_telegram_adapter(
        ...     bot_token="123456:ABC-DEF...",
        ...     webhook_secret="my-secret"
        ... )
    """
    # Try to get from settings if not provided
    if not bot_token:
        bot_token = getattr(settings, "TELEGRAM_BOT_TOKEN", None)
    
    if not webhook_secret:
        webhook_secret = getattr(settings, "TELEGRAM_WEBHOOK_SECRET", None)
    
    if not bot_token:
        raise PlatformError(
            "Telegram bot token not provided. "
            "Set TELEGRAM_BOT_TOKEN environment variable or pass bot_token parameter."
        )
    
    return TelegramAdapter(
        bot_token=bot_token,
        webhook_secret=webhook_secret
    )


def get_adapter_for_project(
    project_id: int,
    platform: str,
    project_config: Optional[Dict[str, Any]] = None
) -> PlatformAdapter:
    """
    Get platform adapter for a specific project.
    
    This function loads platform configuration from project settings
    and creates the appropriate adapter.
    
    Args:
        project_id: Project ID
        platform: Platform name
        project_config: Optional project configuration dictionary
    
    Returns:
        PlatformAdapter instance
    
    Example:
        >>> adapter = get_adapter_for_project(
        ...     project_id=1,
        ...     platform="telegram"
        ... )
    """
    # In a real implementation, this would load project-specific
    # platform configuration from the database
    
    if not project_config:
        # Load from project settings (to be implemented)
        # For now, use global settings
        project_config = {}
    
    # Get platform-specific config
    platform_config = project_config.get(f"{platform}_config", {})
    
    # Create adapter
    return PlatformAdapterFactory.create_adapter(platform, platform_config)
