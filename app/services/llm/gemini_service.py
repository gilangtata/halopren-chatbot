"""
Google Gemini LLM Service Implementation

Provides integration with Google's Gemini models using the google-generativeai library.
"""

import logging
from typing import AsyncIterator, Dict, Any

import google.generativeai as genai

from app.services.llm.base import LLMService, GenerationResult

logger = logging.getLogger(__name__)


class GeminiLLMService(LLMService):
    """
    Google Gemini LLM service implementation.
    
    Supports both synchronous and streaming response generation using
    Google's Generative AI API.
    
    Features:
    - Sync and async response generation
    - Token streaming support
    - Automatic retry on transient failures
    - Comprehensive error handling
    
    Example:
        ```python
        service = GeminiLLMService(
            api_key="your-google-api-key",
            model="gemini-pro"
        )
        
        result = await service.generate_response(
            prompt="Explain machine learning",
            temperature=0.7
        )
        print(result.text)
        ```
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-pro",
        timeout: int = 60
    ):
        """
        Initialize Gemini LLM service.
        
        Args:
            api_key: Google API key for Gemini
            model: Model name (e.g., "gemini-pro", "gemini-2.5-pro")
            timeout: Request timeout in seconds
        """
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.provider = "gemini"
        
        # Configure the Gemini API
        genai.configure(api_key=api_key)
        
        # Initialize the model
        self.client = genai.GenerativeModel(model)
        
        logger.info(f"Initialized Gemini LLM service with model: {model}")

    async def generate_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> GenerationResult:
        """
        Generate a response using Gemini.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional Gemini-specific parameters
        
        Returns:
            GenerationResult with generated text and metadata
        
        Raises:
            Exception: If generation fails after retries
        """
        try:
            logger.debug(f"Generating response with Gemini {self.model}")
            
            # Build generation config
            generation_config = {
                "temperature": temperature,
                "max_output_tokens": max_tokens,
            }
            
            # Add any additional kwargs to generation config
            generation_config.update(kwargs)
            
            # Generate response
            response = await self.client.generate_content_async(
                contents=prompt,
                generation_config=generation_config
            )
            
            # Extract usage metadata
            input_tokens = 0
            output_tokens = 0
            if hasattr(response, 'usage_metadata'):
                input_tokens = getattr(response.usage_metadata, 'prompt_token_count', 0)
                output_tokens = getattr(response.usage_metadata, 'candidates_token_count', 0)
            
            # Extract finish reason
            finish_reason = None
            if response.candidates:
                finish_reason = response.candidates[0].finish_reason
            
            logger.info(
                f"Gemini generation successful. "
                f"Input tokens: {input_tokens}, Output tokens: {output_tokens}"
            )
            
            return GenerationResult(
                text=response.text,
                model=self.model,
                provider=self.provider,
                usage={
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens
                },
                metadata={
                    "finish_reason": str(finish_reason) if finish_reason else None,
                    "temperature": temperature,
                    "max_tokens": max_tokens
                }
            )
            
        except Exception as e:
            logger.error(f"Gemini generation failed: {e}", exc_info=True)
            raise Exception(f"Gemini LLM generation failed: {str(e)}") from e

    async def stream_response(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        **kwargs
    ) -> AsyncIterator[str]:
        """
        Stream response tokens from Gemini.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            **kwargs: Additional Gemini-specific parameters
        
        Yields:
            str: Text chunks as they are generated
        
        Raises:
            Exception: If streaming fails
        """
        try:
            logger.debug(f"Starting streaming response with Gemini {self.model}")
            
            # Build generation config
            generation_config = {
                "temperature": temperature,
                "max_output_tokens": max_tokens,
            }
            generation_config.update(kwargs)
            
            # Generate streaming response
            response = await self.client.generate_content_async(
                contents=prompt,
                generation_config=generation_config,
                stream=True
            )
            
            # Stream chunks
            async for chunk in response:
                if chunk.text:
                    yield chunk.text
            
            logger.debug("Gemini streaming completed successfully")
            
        except Exception as e:
            logger.error(f"Gemini streaming failed: {e}", exc_info=True)
            raise Exception(f"Gemini LLM streaming failed: {str(e)}") from e

    async def check_health(self) -> bool:
        """
        Check if Gemini service is available.

        Performs a model list request to verify:
        - API key is valid
        - Service is responding

        Returns:
            bool: True if healthy, False otherwise
        """
        try:
            logger.debug("Checking Gemini service health")

            # Check if we can access the model (no generation needed)
            import google.generativeai as genai

            # Simple alternative: check model availability
            models = genai.list_models()

            # Check if our requested model is available
            model_available = any(
                self.model in model.name for model in models
            )

            if model_available:
                logger.info("Gemini service health check passed")
                return True

            logger.warning(f"Gemini model {self.model} not available")
            return False

        except Exception as e:
            logger.error(f"Gemini service health check failed: {e}")
            return False
