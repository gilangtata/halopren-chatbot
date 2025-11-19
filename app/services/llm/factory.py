"""
LLM Service Factory

Provides factory function to instantiate the appropriate LLM service
based on configuration.
"""

import logging
from typing import Optional

from app.core.config import settings
from app.services.llm.base import LLMService
from app.services.llm.gemini_service import GeminiLLMService
from app.services.llm.openai_service import OpenAILLMService
from app.services.llm.anthropic_service import AnthropicLLMService

logger = logging.getLogger(__name__)


def get_llm_service(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None
) -> LLMService:
    """
    Factory function to get LLM service based on configuration.
    
    This function reads from environment variables (via settings) to determine
    which LLM provider to use and instantiates the appropriate service.
    
    Priority order for provider selection:
    1. Explicit provider parameter
    2. LLM_PROVIDER environment variable
    3. Auto-detect based on available API keys (Gemini > OpenAI > Anthropic)
    
    Args:
        provider: Optional provider override ("gemini", "openai", "anthropic")
        model: Optional model override
        api_key: Optional API key override
    
    Returns:
        LLMService: Configured LLM service instance
    
    Raises:
        ValueError: If no valid provider configuration is found
    
    Example:
        ```python
        # Use default configuration from environment
        llm_service = get_llm_service()
        
        # Override provider
        llm_service = get_llm_service(provider="openai", model="gpt-4")
        
        # Use in application
        result = await llm_service.generate_response("Hello")
        ```
    """
    # Determine provider
    provider = provider or settings.llm_provider.lower()
    
    logger.info(f"Initializing LLM service with provider: {provider}")
    
    # Gemini provider
    if provider == "gemini" or provider == "google":
        api_key = api_key or settings.google_api_key
        model = model or settings.llm_model or "gemini-pro"
        
        if not api_key:
            raise ValueError(
                "Google API key not found. Set GOOGLE_API_KEY environment variable."
            )
        
        logger.info(f"Creating Gemini LLM service with model: {model}")
        return GeminiLLMService(
            api_key=api_key,
            model=model,
            timeout=60
        )
    
    # OpenAI provider
    elif provider == "openai":
        api_key = api_key or settings.openai_api_key
        model = model or settings.llm_model or "gpt-4"
        
        if not api_key:
            raise ValueError(
                "OpenAI API key not found. Set OPENAI_API_KEY environment variable."
            )
        
        logger.info(f"Creating OpenAI LLM service with model: {model}")
        return OpenAILLMService(
            api_key=api_key,
            model=model,
            timeout=60
        )
    
    # Anthropic provider
    elif provider == "anthropic" or provider == "claude":
        api_key = api_key or settings.anthropic_api_key
        model = model or settings.llm_model or "claude-3-sonnet-20240229"
        
        if not api_key:
            raise ValueError(
                "Anthropic API key not found. Set ANTHROPIC_API_KEY environment variable."
            )
        
        logger.info(f"Creating Anthropic LLM service with model: {model}")
        return AnthropicLLMService(
            api_key=api_key,
            model=model,
            timeout=60
        )
    
    else:
        # Try to auto-detect based on available API keys
        logger.warning(
            f"Unknown provider '{provider}'. Attempting auto-detection..."
        )
        
        if settings.google_api_key:
            logger.info("Auto-detected Google API key, using Gemini")
            return GeminiLLMService(
                api_key=settings.google_api_key,
                model=settings.llm_model or "gemini-pro",
                timeout=60
            )
        elif settings.openai_api_key:
            logger.info("Auto-detected OpenAI API key, using OpenAI")
            return OpenAILLMService(
                api_key=settings.openai_api_key,
                model=settings.llm_model or "gpt-4",
                timeout=60
            )
        elif settings.anthropic_api_key:
            logger.info("Auto-detected Anthropic API key, using Claude")
            return AnthropicLLMService(
                api_key=settings.anthropic_api_key,
                model=settings.llm_model or "claude-3-sonnet-20240229",
                timeout=60
            )
        else:
            raise ValueError(
                f"Unsupported LLM provider: {provider}. "
                "Supported providers: gemini, openai, anthropic. "
                "Please set one of: GOOGLE_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY"
            )


async def check_llm_health() -> dict:
    """
    Check health of configured LLM service.
    
    Returns:
        dict: Health status with provider, model, and availability
    
    Example:
        ```python
        health = await check_llm_health()
        print(f"LLM Status: {health['status']}")
        print(f"Provider: {health['provider']}")
        ```
    """
    try:
        llm_service = get_llm_service()
        
        is_healthy = await llm_service.check_health()
        
        return {
            "status": "healthy" if is_healthy else "unhealthy",
            "provider": llm_service.get_provider_name(),
            "model": llm_service.get_model_name(),
            "available": is_healthy
        }
    except Exception as e:
        logger.error(f"LLM health check failed: {e}")
        return {
            "status": "error",
            "provider": "unknown",
            "model": "unknown",
            "available": False,
            "error": str(e)
        }
