"""
OpenAI LLM Service Implementation

Provides integration with OpenAI's GPT models using the openai library.
"""

import logging
from typing import AsyncIterator, Dict, Any

from openai import AsyncOpenAI

from app.services.llm.base import LLMService, GenerationResult

logger = logging.getLogger(__name__)


class OpenAILLMService(LLMService):
    """
    OpenAI LLM service implementation.
    
    Supports GPT-4, GPT-4 Turbo, and GPT-3.5 models with both
    synchronous and streaming response generation.
    
    Features:
    - Support for all GPT models (GPT-4, GPT-3.5, etc.)
    - Sync and async response generation
    - Token streaming support
    - Automatic retry on transient failures
    - Comprehensive error handling
    
    Example:
        ```python
        service = OpenAILLMService(
            api_key="your-openai-api-key",
            model="gpt-4"
        )
        
        result = await service.generate_response(
            prompt="Explain neural networks",
            temperature=0.7
        )
        print(result.text)
        ```
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4",
        timeout: int = 60
    ):
        """
        Initialize OpenAI LLM service.
        
        Args:
            api_key: OpenAI API key
            model: Model name (e.g., "gpt-4", "gpt-4-turbo", "gpt-3.5-turbo")
            timeout: Request timeout in seconds
        """
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.provider = "openai"
        
        # Initialize OpenAI client
        self.client = AsyncOpenAI(
            api_key=api_key,
            timeout=timeout
        )
        
        logger.info(f"Initialized OpenAI LLM service with model: {model}")

    async def generate_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> GenerationResult:
        """
        Generate a response using OpenAI.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature (0.0 to 2.0)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional OpenAI-specific parameters
                (e.g., top_p, frequency_penalty, presence_penalty)
        
        Returns:
            GenerationResult with generated text and metadata
        
        Raises:
            Exception: If generation fails after retries
        """
        try:
            logger.debug(f"Generating response with OpenAI {self.model}")
            
            # Build messages for chat completion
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
            
            # Add any additional kwargs
            request_params.update(kwargs)
            
            # Generate response
            response = await self.client.chat.completions.create(**request_params)
            
            # Extract response data
            message_content = response.choices[0].message.content
            finish_reason = response.choices[0].finish_reason
            
            # Extract usage data
            usage_data = {
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            }
            
            logger.info(
                f"OpenAI generation successful. "
                f"Input tokens: {usage_data['input_tokens']}, "
                f"Output tokens: {usage_data['output_tokens']}"
            )
            
            return GenerationResult(
                text=message_content,
                model=self.model,
                provider=self.provider,
                usage=usage_data,
                metadata={
                    "finish_reason": finish_reason,
                    "response_id": response.id,
                    "temperature": temperature,
                    "max_tokens": max_tokens
                }
            )
            
        except Exception as e:
            logger.error(f"OpenAI generation failed: {e}", exc_info=True)
            raise Exception(f"OpenAI LLM generation failed: {str(e)}") from e

    async def stream_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncIterator[str]:
        """
        Stream response tokens from OpenAI.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            **kwargs: Additional OpenAI-specific parameters
        
        Yields:
            str: Text chunks as they are generated
        
        Raises:
            Exception: If streaming fails
        """
        try:
            logger.debug(f"Starting streaming response with OpenAI {self.model}")
            
            # Build messages for chat completion
            messages = [
                {"role": "user", "content": prompt}
            ]
            
            # Build request parameters
            request_params = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True
            }
            request_params.update(kwargs)
            
            # Generate streaming response
            stream = await self.client.chat.completions.create(**request_params)
            
            # Stream chunks
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
            
            logger.debug("OpenAI streaming completed successfully")
            
        except Exception as e:
            logger.error(f"OpenAI streaming failed: {e}", exc_info=True)
            raise Exception(f"OpenAI LLM streaming failed: {str(e)}") from e

    async def check_health(self) -> bool:
        """
        Check if OpenAI service is available.
        
        Performs a simple generation request to verify:
        - API key is valid
        - Model is accessible
        - Service is responding
        
        Returns:
            bool: True if healthy, False otherwise
        """
        try:
            logger.debug("Checking OpenAI service health")
            
            # Simple test prompt
            messages = [
                {"role": "user", "content": "Hello"}
            ]
            
            # Try to generate a minimal response
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.1,
                max_tokens=5
            )
            
            # If we get a response, service is healthy
            if response and response.choices[0].message.content:
                logger.info("OpenAI service health check passed")
                return True
            
            logger.warning("OpenAI service health check failed: No response content")
            return False
            
        except Exception as e:
            logger.error(f"OpenAI service health check failed: {e}")
            return False
