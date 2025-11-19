"""
Abstract LLM Service Interface

Defines the contract for all LLM service implementations.
This interface ensures consistency across different LLM providers.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Dict, Any, AsyncIterator, List


@dataclass
class GenerationResult:
    """
    Result from LLM generation.
    
    Attributes:
        text: Generated text response
        model: Model name used for generation
        provider: Provider name (gemini, openai, anthropic)
        usage: Token usage statistics
        metadata: Additional metadata (finish_reason, response_id, etc.)
    """
    text: str
    model: str
    provider: str
    usage: Dict[str, Any]
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "text": self.text,
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage,
            "metadata": self.metadata
        }


class LLMService(ABC):
    """
    Abstract base class for LLM service implementations.
    
    All LLM providers (Gemini, OpenAI, Anthropic) must implement this interface
    to ensure consistent behavior across the application.
    
    Example Usage:
        ```python
        # Initialize service
        llm_service = GeminiLLMService(api_key="your-key", model="gemini-pro")
        
        # Generate response
        result = await llm_service.generate_response(
            prompt="What is RAG?",
            temperature=0.7,
            max_tokens=500
        )
        print(result.text)
        
        # Stream response
        async for token in llm_service.stream_response(prompt="Explain AI"):
            print(token, end="", flush=True)
        
        # Check health
        is_healthy = await llm_service.check_health()
        ```
    """

    @abstractmethod
    async def generate_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> GenerationResult:
        """
        Generate a response from the LLM.
        
        Args:
            prompt: The input prompt for the LLM
            temperature: Sampling temperature (0.0 to 1.0)
                - Lower values (0.0-0.3): More focused and deterministic
                - Medium values (0.4-0.7): Balanced creativity
                - Higher values (0.8-1.0): More creative and random
            max_tokens: Maximum number of tokens to generate
            **kwargs: Additional provider-specific parameters
        
        Returns:
            GenerationResult containing the generated text and metadata
        
        Raises:
            Exception: If generation fails
        
        Example:
            ```python
            result = await llm_service.generate_response(
                prompt="Explain quantum computing in simple terms",
                temperature=0.5,
                max_tokens=200
            )
            print(f"Response: {result.text}")
            print(f"Tokens used: {result.usage['total_tokens']}")
            ```
        """
        pass

    @abstractmethod
    async def stream_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncIterator[str]:
        """
        Stream response tokens from the LLM as they are generated.
        
        This method enables real-time streaming of the LLM response,
        which is useful for providing immediate feedback to users.
        
        Args:
            prompt: The input prompt for the LLM
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum number of tokens to generate
            **kwargs: Additional provider-specific parameters
        
        Yields:
            str: Individual tokens or chunks of text as they are generated
        
        Raises:
            Exception: If streaming fails
        
        Example:
            ```python
            async for token in llm_service.stream_response(
                prompt="Write a story about AI",
                temperature=0.8
            ):
                print(token, end="", flush=True)
            ```
        """
        pass

    @abstractmethod
    async def check_health(self) -> bool:
        """
        Check if the LLM service is available and healthy.
        
        This method should verify:
        - API credentials are valid
        - Service endpoint is reachable
        - Model is accessible
        
        Returns:
            bool: True if service is healthy, False otherwise
        
        Example:
            ```python
            if await llm_service.check_health():
                print("LLM service is ready")
            else:
                print("LLM service is unavailable")
            ```
        """
        pass

    def get_model_name(self) -> str:
        """
        Get the model name being used by this service.
        
        Returns:
            str: Model name (e.g., "gemini-pro", "gpt-4", "claude-3-sonnet")
        """
        return getattr(self, 'model', 'unknown')

    def get_provider_name(self) -> str:
        """
        Get the provider name for this service.
        
        Returns:
            str: Provider name (e.g., "gemini", "openai", "anthropic")
        """
        return getattr(self, 'provider', 'unknown')
