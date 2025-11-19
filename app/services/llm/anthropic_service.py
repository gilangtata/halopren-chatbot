"""
Anthropic Claude LLM Service Implementation

Provides integration with Anthropic's Claude models using the anthropic library.
"""

import logging
from typing import AsyncIterator, Dict, Any

from anthropic import AsyncAnthropic

from app.services.llm.base import LLMService, GenerationResult

logger = logging.getLogger(__name__)


class AnthropicLLMService(LLMService):
    """
    Anthropic Claude LLM service implementation.
    
    Supports Claude 3 models (Opus, Sonnet, Haiku) with both
    synchronous and streaming response generation.
    
    Features:
    - Support for all Claude 3 models
    - Sync and async response generation
    - Token streaming support
    - Automatic retry on transient failures
    - Comprehensive error handling
    
    Example:
        ```python
        service = AnthropicLLMService(
            api_key="your-anthropic-api-key",
            model="claude-3-sonnet-20240229"
        )
        
        result = await service.generate_response(
            prompt="Explain quantum computing",
            temperature=0.7
        )
        print(result.text)
        ```
    """

    def __init__(
        self,
        api_key: str,
        model: str = "claude-3-sonnet-20240229",
        timeout: int = 60
    ):
        """
        Initialize Anthropic LLM service.
        
        Args:
            api_key: Anthropic API key
            model: Model name (e.g., "claude-3-opus-20240229", 
                   "claude-3-sonnet-20240229", "claude-3-haiku-20240307")
            timeout: Request timeout in seconds
        """
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.provider = "anthropic"
        
        # Initialize Anthropic client
        self.client = AsyncAnthropic(
            api_key=api_key,
            timeout=timeout
        )
        
        logger.info(f"Initialized Anthropic LLM service with model: {model}")

    async def generate_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> GenerationResult:
        """
        Generate a response using Anthropic Claude.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional Anthropic-specific parameters
                (e.g., top_p, top_k, system)
        
        Returns:
            GenerationResult with generated text and metadata
        
        Raises:
            Exception: If generation fails after retries
        """
        try:
            logger.debug(f"Generating response with Anthropic {self.model}")
            
            # Extract system message if provided
            system_message = kwargs.pop("system", None)
            
            # Build messages for Claude
            messages = [
                {"role": "user", "content": prompt}
            ]
            
            # Build request parameters
            request_params = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            
            # Add system message if provided
            if system_message:
                request_params["system"] = system_message
            
            # Add any additional kwargs
            request_params.update(kwargs)
            
            # Generate response
            response = await self.client.messages.create(**request_params)
            
            # Extract response data
            message_content = response.content[0].text
            stop_reason = response.stop_reason
            
            # Extract usage data
            usage_data = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens
            }
            
            logger.info(
                f"Anthropic generation successful. "
                f"Input tokens: {usage_data['input_tokens']}, "
                f"Output tokens: {usage_data['output_tokens']}"
            )
            
            return GenerationResult(
                text=message_content,
                model=self.model,
                provider=self.provider,
                usage=usage_data,
                metadata={
                    "stop_reason": stop_reason,
                    "response_id": response.id,
                    "temperature": temperature,
                    "max_tokens": max_tokens
                }
            )
            
        except Exception as e:
            logger.error(f"Anthropic generation failed: {e}", exc_info=True)
            raise Exception(f"Anthropic LLM generation failed: {str(e)}") from e

    async def stream_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncIterator[str]:
        """
        Stream response tokens from Anthropic Claude.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            **kwargs: Additional Anthropic-specific parameters
        
        Yields:
            str: Text chunks as they are generated
        
        Raises:
            Exception: If streaming fails
        """
        try:
            logger.debug(f"Starting streaming response with Anthropic {self.model}")
            
            # Extract system message if provided
            system_message = kwargs.pop("system", None)
            
            # Build messages for Claude
            messages = [
                {"role": "user", "content": prompt}
            ]
            
            # Build request parameters
            request_params = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            
            # Add system message if provided
            if system_message:
                request_params["system"] = system_message
            
            # Add any additional kwargs
            request_params.update(kwargs)
            
            # Generate streaming response
            async with self.client.messages.stream(**request_params) as stream:
                async for text in stream.text_stream:
                    yield text
            
            logger.debug("Anthropic streaming completed successfully")
            
        except Exception as e:
            logger.error(f"Anthropic streaming failed: {e}", exc_info=True)
            raise Exception(f"Anthropic LLM streaming failed: {str(e)}") from e

    async def check_health(self) -> bool:
        """
        Check if Anthropic service is available.
        
        Performs a simple generation request to verify:
        - API key is valid
        - Model is accessible
        - Service is responding
        
        Returns:
            bool: True if healthy, False otherwise
        """
        try:
            logger.debug("Checking Anthropic service health")
            
            # Simple test prompt
            messages = [
                {"role": "user", "content": "Hello"}
            ]
            
            # Try to generate a minimal response
            response = await self.client.messages.create(
                model=self.model,
                messages=messages,
                temperature=0.1,
                max_tokens=5
            )
            
            # If we get a response, service is healthy
            if response and response.content[0].text:
                logger.info("Anthropic service health check passed")
                return True
            
            logger.warning("Anthropic service health check failed: No response content")
            return False
            
        except Exception as e:
            logger.error(f"Anthropic service health check failed: {e}")
            return False
