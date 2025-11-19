"""
Pydantic schemas for chat API endpoints.

Defines request and response models for the generic chat API.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """
    Schema for chat request.
    
    Used for the generic chat API endpoint that supports both
    synchronous and streaming response modes.
    """
    
    message: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="User's message/question",
        examples=["How do I reset my password?"]
    )
    
    conversation_id: Optional[UUID] = Field(
        None,
        description="Optional conversation ID for multi-turn conversations. "
                    "If not provided, a new conversation will be created."
    )
    
    stream: bool = Field(
        default=False,
        description="Whether to stream the response using Server-Sent Events (SSE)"
    )
    
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of document chunks to retrieve for context"
    )
    
    similarity_threshold: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Minimum similarity score for retrieved chunks (0.0-1.0)"
    )
    
    temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        description="LLM temperature for response generation (0.0-2.0). "
                    "Lower values are more focused, higher values more creative."
    )
    
    max_tokens: int = Field(
        default=1000,
        ge=1,
        le=4000,
        description="Maximum number of tokens to generate"
    )
    
    @field_validator("message")
    @classmethod
    def validate_message(cls, v: str) -> str:
        """Validate message is not empty after stripping."""
        if not v or not v.strip():
            raise ValueError("Message cannot be empty")
        return v.strip()
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "message": "How do I reset my password?",
                "conversation_id": "123e4567-e89b-12d3-a456-426614174000",
                "stream": False,
                "top_k": 5,
                "similarity_threshold": 0.7,
                "temperature": 0.7,
                "max_tokens": 1000
            }
        }
    }


class ChatSource(BaseModel):
    """
    Schema for a source document/chunk used in response generation.
    
    Provides attribution and traceability for generated responses.
    """
    
    chunk_id: int = Field(..., description="Document chunk ID")
    document_id: int = Field(..., description="Source document ID")
    document_name: str = Field(..., description="Source document filename")
    chunk_index: int = Field(..., description="Chunk index within document")
    similarity_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Similarity score (0.0-1.0)"
    )
    page_number: Optional[int] = Field(
        None,
        description="Page number in source document (if available)"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "chunk_id": 123,
                "document_id": 45,
                "document_name": "user_guide.pdf",
                "chunk_index": 5,
                "similarity_score": 0.89,
                "page_number": 12
            }
        }
    }


class ChatMetadata(BaseModel):
    """
    Schema for chat response metadata.
    
    Provides information about the generation process and resource usage.
    """
    
    model: str = Field(..., description="LLM model used for generation")
    provider: str = Field(..., description="LLM provider (gemini, openai, anthropic)")
    num_sources: int = Field(..., description="Number of source chunks used")
    retrieval_time_ms: float = Field(..., description="Time spent on retrieval (milliseconds)")
    generation_time_ms: Optional[float] = Field(
        None,
        description="Time spent on generation (milliseconds)"
    )
    usage: Optional[Dict[str, Any]] = Field(
        None,
        description="Token usage information (prompt_tokens, completion_tokens, total_tokens)"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "model": "gemini-pro",
                "provider": "gemini",
                "num_sources": 3,
                "retrieval_time_ms": 125.5,
                "generation_time_ms": 850.2,
                "usage": {
                    "prompt_tokens": 450,
                    "completion_tokens": 120,
                    "total_tokens": 570
                }
            }
        }
    }


class ChatResponse(BaseModel):
    """
    Schema for synchronous chat response.
    
    Contains the generated response, sources, and metadata.
    """
    
    response: str = Field(
        ...,
        description="Generated response text"
    )
    
    conversation_id: UUID = Field(
        ...,
        description="Conversation ID (created if not provided in request)"
    )
    
    sources: List[ChatSource] = Field(
        default_factory=list,
        description="List of source documents/chunks used for generation"
    )
    
    metadata: ChatMetadata = Field(
        ...,
        description="Metadata about the generation process"
    )
    
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="Response timestamp"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "response": "To reset your password, follow these steps:\n1. Click 'Forgot Password' on the login page\n2. Enter your email address\n3. Check your email for a reset link\n4. Click the link and create a new password",
                "conversation_id": "123e4567-e89b-12d3-a456-426614174000",
                "sources": [
                    {
                        "chunk_id": 123,
                        "document_id": 45,
                        "document_name": "user_guide.pdf",
                        "chunk_index": 5,
                        "similarity_score": 0.89,
                        "page_number": 12
                    }
                ],
                "metadata": {
                    "model": "gemini-pro",
                    "provider": "gemini",
                    "num_sources": 3,
                    "retrieval_time_ms": 125.5,
                    "generation_time_ms": 850.2,
                    "usage": {
                        "prompt_tokens": 450,
                        "completion_tokens": 120,
                        "total_tokens": 570
                    }
                },
                "timestamp": "2025-11-12T10:30:00Z"
            }
        }
    }


class StreamingChatChunk(BaseModel):
    """
    Schema for streaming chat response chunk.
    
    Used for Server-Sent Events (SSE) streaming responses.
    Each chunk contains a token or piece of the response.
    """
    
    type: str = Field(
        ...,
        description="Chunk type: 'token', 'metadata', 'done', 'error'"
    )
    
    content: Optional[str] = Field(
        None,
        description="Token content (for type='token')"
    )
    
    conversation_id: Optional[UUID] = Field(
        None,
        description="Conversation ID (sent with first chunk)"
    )
    
    sources: Optional[List[ChatSource]] = Field(
        None,
        description="Source documents (sent with type='metadata')"
    )
    
    metadata: Optional[ChatMetadata] = Field(
        None,
        description="Generation metadata (sent with type='metadata')"
    )
    
    error: Optional[str] = Field(
        None,
        description="Error message (for type='error')"
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "type": "token",
                    "content": "To reset your password",
                    "conversation_id": "123e4567-e89b-12d3-a456-426614174000"
                },
                {
                    "type": "metadata",
                    "sources": [
                        {
                            "chunk_id": 123,
                            "document_id": 45,
                            "document_name": "user_guide.pdf",
                            "chunk_index": 5,
                            "similarity_score": 0.89
                        }
                    ],
                    "metadata": {
                        "model": "gemini-pro",
                        "provider": "gemini",
                        "num_sources": 3,
                        "retrieval_time_ms": 125.5
                    }
                },
                {
                    "type": "done"
                }
            ]
        }
    }


class ChatHealthResponse(BaseModel):
    """
    Schema for chat service health check response.
    """
    
    status: str = Field(..., description="Service status (healthy, degraded, unhealthy)")
    llm_available: bool = Field(..., description="Whether LLM service is available")
    retrieval_available: bool = Field(..., description="Whether retrieval service is available")
    conversation_available: bool = Field(..., description="Whether conversation service is available")
    details: Optional[Dict[str, Any]] = Field(
        None,
        description="Additional health check details"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "healthy",
                "llm_available": True,
                "retrieval_available": True,
                "conversation_available": True,
                "details": {
                    "llm_provider": "gemini",
                    "llm_model": "gemini-pro"
                }
            }
        }
    }
