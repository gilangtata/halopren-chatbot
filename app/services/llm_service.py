"""
LLM Integration Service for RAG Generation

Provides integration with LLM providers:
- OpenAI (GPT-4, GPT-3.5)
- Anthropic (Claude)

Features:
- Multiple provider support with fallback
- Streaming and non-streaming responses
- Prompt template management
- Token usage tracking
- Error handling and retry logic
"""

import logging
import os
from typing import Optional, Dict, Any, AsyncIterator, List
from dataclasses import dataclass
from enum import Enum

import httpx
from openai import AsyncOpenAI
from anthropic import AsyncAnthropic
import google.generativeai as genai

from app.services.retrieval_service import SearchResult

logger = logging.getLogger(__name__)


class LLMProvider(str, Enum):
    """Supported LLM providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"


@dataclass
class LLMConfig:
    """LLM configuration."""
    provider: LLMProvider
    model: str
    api_key: str
    temperature: float = 0.7
    max_tokens: int = 2000
    timeout: int = 60


@dataclass
class SourceChunkModel:
    """Source chunk model for RAG output."""
    chunk_id: int
    document_id: int
    chunk_text: str
    relevance_score: float
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "chunk_text": self.chunk_text,
            "relevance_score": self.relevance_score,
            "metadata": self.metadata
        }


@dataclass
class RAGResponse:
    """Structured RAG generation response."""
    generated_text: str
    source_chunks: List[SourceChunkModel]
    model: str
    provider: str
    usage: Dict[str, Any]
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "generated_text": self.generated_text,
            "source_chunks": [chunk.to_dict() for chunk in self.source_chunks],
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage,
            "metadata": self.metadata
        }


@dataclass
class LLMResponse:
    """LLM generation response (legacy - kept for backward compatibility)."""
    text: str
    model: str
    provider: str
    usage: Dict[str, Any]
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "text": self.text,
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage,
            "metadata": self.metadata
        }


class RAGPromptTemplate:
    """RAG prompt templates for different LLM providers."""

    @staticmethod
    def build_rag_prompt(
        query: str,
        context: str,
        system_instruction: Optional[str] = None
    ) -> str:
        """
        Build RAG prompt from query and context.

        Args:
            query: User's question
            context: Retrieved context from documents
            system_instruction: Optional system-level instruction

        Returns:
            Formatted prompt string
        """
        if system_instruction is None:
            system_instruction = (
                "You are a helpful AI assistant. Answer the user's question "
                "based on the provided context. If the context doesn't contain "
                "enough information to answer the question, say so clearly. "
                "Always cite your sources using the document references provided."
            )

        prompt = f"""{system_instruction}

Context from documents:
{context}

User's question: {query}

Please provide a comprehensive answer based on the context above. Include source citations in your answer."""

        return prompt

    @staticmethod
    def build_openai_messages(
        query: str,
        context: str,
        system_instruction: Optional[str] = None
    ) -> List[Dict[str, str]]:
        """Build OpenAI chat messages format."""
        if system_instruction is None:
            system_instruction = (
                "You are a helpful AI assistant. Answer questions based on "
                "the provided context. Cite sources using document references."
            )

        return [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": f"Context:\n{context}"},
            {"role": "user", "content": f"Question: {query}"}
        ]

    @staticmethod
    def build_anthropic_prompt(
        query: str,
        context: str,
        system_instruction: Optional[str] = None
    ) -> str:
        """Build Anthropic Claude prompt format."""
        if system_instruction is None:
            system_instruction = (
                "You are a helpful AI assistant. Answer questions accurately "
                "based on the provided context, citing sources."
            )

        return f"""{system_instruction}

<context>
{context}
</context>

<question>
{query}
</question>

Please provide a comprehensive answer with source citations."""

    @staticmethod
    def build_google_prompt(
        query: str,
        context: str,
        system_instruction: Optional[str] = None
    ) -> str:
        """Build Google Gemini prompt format."""
        if system_instruction is None:
            system_instruction = (
                "You are a helpful AI assistant. Answer questions accurately "
                "based on the provided context, citing sources."
            )

        return f"""{system_instruction}

Context from documents:
{context}

User's question: {query}

Please provide a comprehensive answer based on the context above. Include source citations in your answer."""


class LLMService:
    """
    Service for LLM integration and RAG generation.

    Supports multiple providers with automatic fallback.
    """

    def __init__(
        self,
        primary_config: Optional[LLMConfig] = None,
        fallback_config: Optional[LLMConfig] = None
    ):
        """
        Initialize LLM service.

        Args:
            primary_config: Primary LLM configuration
            fallback_config: Fallback LLM configuration
        """
        self.logger = logging.getLogger(f"{__name__}.LLMService")

        # Load from environment if not provided
        self.primary_config = primary_config or self._load_default_config()
        self.fallback_config = fallback_config

        # Initialize clients
        self.clients: Dict[LLMProvider, Any] = {}
        self._initialize_clients()

    def _load_default_config(self) -> LLMConfig:
        """Load default LLM config from environment."""
        # Try Google Gemini first (to match task-master-ai config)
        google_key = os.getenv("GOOGLE_API_KEY")
        if google_key:
            return LLMConfig(
                provider=LLMProvider.GOOGLE,
                model=os.getenv("GOOGLE_MODEL", "gemini-2.5-pro"),
                api_key=google_key,
                temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
                max_tokens=int(os.getenv("LLM_MAX_TOKENS", "65536"))
            )

        # Try OpenAI
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            return LLMConfig(
                provider=LLMProvider.OPENAI,
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                api_key=openai_key,
                temperature=float(os.getenv("LLM_TEMPERATURE", "0.7")),
                max_tokens=int(os.getenv("LLM_MAX_TOKENS", "2000"))
            )

        # Try Anthropic
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        if anthropic_key:
            return LLMConfig(
                provider=LLMProvider.ANTHROPIC,
                model=os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"),
                api_key=anthropic_key,
                temperature=float(os.getenv("LLM_TEMPERATURE", "0.7")),
                max_tokens=int(os.getenv("LLM_MAX_TOKENS", "2000"))
            )

        raise ValueError(
            "No LLM API keys found. Set GOOGLE_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY"
        )

    def _initialize_clients(self) -> None:
        """Initialize LLM provider clients."""
        if self.primary_config.provider == LLMProvider.OPENAI:
            self.clients[LLMProvider.OPENAI] = AsyncOpenAI(
                api_key=self.primary_config.api_key,
                timeout=self.primary_config.timeout
            )
        elif self.primary_config.provider == LLMProvider.ANTHROPIC:
            self.clients[LLMProvider.ANTHROPIC] = AsyncAnthropic(
                api_key=self.primary_config.api_key,
                timeout=self.primary_config.timeout
            )
        elif self.primary_config.provider == LLMProvider.GOOGLE:
            # Configure Google Generative AI
            genai.configure(api_key=self.primary_config.api_key)
            self.clients[LLMProvider.GOOGLE] = genai.GenerativeModel(self.primary_config.model)

        # Initialize fallback if provided
        if self.fallback_config:
            if self.fallback_config.provider == LLMProvider.OPENAI:
                self.clients[LLMProvider.OPENAI] = AsyncOpenAI(
                    api_key=self.fallback_config.api_key,
                    timeout=self.fallback_config.timeout
                )
            elif self.fallback_config.provider == LLMProvider.ANTHROPIC:
                self.clients[LLMProvider.ANTHROPIC] = AsyncAnthropic(
                    api_key=self.fallback_config.api_key,
                    timeout=self.fallback_config.timeout
                )
            elif self.fallback_config.provider == LLMProvider.GOOGLE:
                genai.configure(api_key=self.fallback_config.api_key)
                self.clients[LLMProvider.GOOGLE] = genai.GenerativeModel(self.fallback_config.model)

    async def generate_rag_response(
        self,
        query: str,
        context: str,
        system_instruction: Optional[str] = None,
        stream: bool = False
    ) -> LLMResponse:
        """
        Generate RAG response using configured LLM.

        Args:
            query: User's question
            context: Retrieved context
            system_instruction: Optional system instruction
            stream: Enable streaming (not yet implemented)

        Returns:
            LLMResponse with generated answer
        """
        config = self.primary_config

        try:
            if config.provider == LLMProvider.OPENAI:
                return await self._generate_openai(
                    query, context, system_instruction, config
                )
            elif config.provider == LLMProvider.ANTHROPIC:
                return await self._generate_anthropic(
                    query, context, system_instruction, config
                )
            elif config.provider == LLMProvider.GOOGLE:
                return await self._generate_google(
                    query, context, system_instruction, config
                )
            else:
                raise ValueError(f"Unsupported provider: {config.provider}")

        except Exception as e:
            self.logger.error(f"Primary LLM failed: {e}")

            # Try fallback if available
            if self.fallback_config:
                self.logger.info("Attempting fallback LLM")
                try:
                    if self.fallback_config.provider == LLMProvider.OPENAI:
                        return await self._generate_openai(
                            query, context, system_instruction, self.fallback_config
                        )
                    elif self.fallback_config.provider == LLMProvider.ANTHROPIC:
                        return await self._generate_anthropic(
                            query, context, system_instruction, self.fallback_config
                        )
                    elif self.fallback_config.provider == LLMProvider.GOOGLE:
                        return await self._generate_google(
                            query, context, system_instruction, self.fallback_config
                        )
                except Exception as fallback_error:
                    self.logger.error(f"Fallback LLM failed: {fallback_error}")

            raise

    async def generate_structured_rag_response(
        self,
        query: str,
        context: str,
        source_chunks: List[SearchResult],
        system_instruction: Optional[str] = None,
        stream: bool = False
    ) -> RAGResponse:
        """
        Generate structured RAG response with source chunk information.

        Args:
            query: User's question
            context: Retrieved context
            source_chunks: List of source chunks used for context
            system_instruction: Optional system instruction
            stream: Enable streaming (not yet implemented)

        Returns:
            RAGResponse with generated text and source chunk information
        """
        config = self.primary_config

        # Generate the text using existing method
        llm_response = await self.generate_rag_response(
            query=query,
            context=context,
            system_instruction=system_instruction,
            stream=stream
        )

        # Convert source chunks to SourceChunkModel
        source_chunk_models = []
        for chunk in source_chunks:
            source_chunk_models.append(SourceChunkModel(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                chunk_text=chunk.chunk_text,
                relevance_score=chunk.similarity_score,
                metadata=chunk.document_metadata
            ))

        # Return structured response
        return RAGResponse(
            generated_text=llm_response.text,
            source_chunks=source_chunk_models,
            model=llm_response.model,
            provider=llm_response.provider,
            usage=llm_response.usage,
            metadata=llm_response.metadata
        )

    async def _generate_openai(
        self,
        query: str,
        context: str,
        system_instruction: Optional[str],
        config: LLMConfig
    ) -> LLMResponse:
        """Generate response using OpenAI."""
        client = self.clients[LLMProvider.OPENAI]

        messages = RAGPromptTemplate.build_openai_messages(
            query, context, system_instruction
        )

        self.logger.info(f"Calling OpenAI {config.model}")

        response = await client.chat.completions.create(
            model=config.model,
            messages=messages,
            temperature=config.temperature,
            max_tokens=config.max_tokens
        )

        return LLMResponse(
            text=response.choices[0].message.content,
            model=config.model,
            provider="openai",
            usage={
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            },
            metadata={
                "finish_reason": response.choices[0].finish_reason,
                "response_id": response.id
            }
        )

    async def _generate_anthropic(
        self,
        query: str,
        context: str,
        system_instruction: Optional[str],
        config: LLMConfig
    ) -> LLMResponse:
        """Generate response using Anthropic Claude."""
        client = self.clients[LLMProvider.ANTHROPIC]

        prompt = RAGPromptTemplate.build_anthropic_prompt(
            query, context, system_instruction
        )

        if system_instruction is None:
            system_instruction = "You are a helpful AI assistant."

        self.logger.info(f"Calling Anthropic {config.model}")

        response = await client.messages.create(
            model=config.model,
            max_tokens=config.max_tokens,
            temperature=config.temperature,
            system=system_instruction,
            messages=[{"role": "user", "content": prompt}]
        )

        return LLMResponse(
            text=response.content[0].text,
            model=config.model,
            provider="anthropic",
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens
            },
            metadata={
                "stop_reason": response.stop_reason,
                "response_id": response.id
            }
        )


    async def _generate_google(
        self,
        query: str,
        context: str,
        system_instruction: Optional[str],
        config: LLMConfig
    ) -> LLMResponse:
        """Generate response using Google Gemini."""
        client = self.clients[LLMProvider.GOOGLE]

        # Build prompt for Gemini
        if system_instruction is None:
            system_instruction = (
                "You are a helpful AI assistant. Answer questions accurately "
                "based on the provided context, citing sources."
            )

        prompt = f"""{system_instruction}

Context from documents:
{context}

User's question: {query}

Please provide a comprehensive answer based on the context above. Include source citations in your answer."""

        self.logger.info(f"Calling Google {config.model}")

        try:
            # Generate response
            response = await client.generate_content_async(
                contents=prompt,
                generation_config={
                    "temperature": config.temperature,
                    "max_output_tokens": config.max_tokens,
                }
            )

            # Extract usage metadata correctly
            input_tokens = 0
            output_tokens = 0
            if hasattr(response, 'usage_metadata'):
                input_tokens = getattr(response.usage_metadata, 'prompt_token_count', 0)
                output_tokens = getattr(response.usage_metadata, 'candidates_token_count', 0)

            return LLMResponse(
                text=response.text,
                model=config.model,
                provider="google",
                usage={
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens
                },
                metadata={
                    "finish_reason": response.finish_reason if hasattr(response, 'finish_reason') else None,
                    "response_id": response.candidates[0].finish_reason if response.candidates else None
                }
            )
        except Exception as e:
            self.logger.error(f"Google Gemini generation failed: {e}")
            raise


def get_llm_service(
    primary_config: Optional[LLMConfig] = None,
    fallback_config: Optional[LLMConfig] = None
) -> LLMService:
    """
    Get LLM service instance.

    Args:
        primary_config: Primary LLM configuration
        fallback_config: Fallback LLM configuration

    Returns:
        LLMService instance
    """
    return LLMService(
        primary_config=primary_config,
        fallback_config=fallback_config
    )
