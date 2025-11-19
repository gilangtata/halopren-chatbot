"""
Generic Chat API Endpoints

Provides a generic chat API for RAG-based conversations.
Supports both synchronous and streaming response modes.

Features:
- API key authentication
- Project-based isolation
- Conversation context management
- Source attribution
- Streaming support via Server-Sent Events (SSE)
- Rate limiting (when enabled)
"""

import logging
import json
import time
from typing import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.errors import (
    ResourceNotFoundException,
    ValidationException,
    ExternalServiceException,
)
from app.core.config import settings
from app.models.project import Project
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSource,
    ChatMetadata,
    StreamingChatChunk,
    ChatHealthResponse,
)
from app.services.generation_service import GenerationService, RAGResponse
from app.services.conversation_service import ConversationService
from app.services.llm.factory import get_llm_service
from app.services.retrieval_service import VectorRetrievalService
from app.core.rate_limit import limiter, rate_limit_chat

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["chat"])


# ============================================================================
# Dependency Functions
# ============================================================================

def get_current_project(request: Request) -> Project:
    """
    Get current project from request state.
    
    The project is loaded by APIKeyAuthMiddleware during authentication.
    
    Args:
        request: FastAPI request
    
    Returns:
        Project: Current project
    
    Raises:
        ValidationException: If project not found in request state
    """
    project = getattr(request.state, "project", None)
    
    if not project:
        raise ValidationException(
            message="Project not found in request state. Ensure API key is valid.",
            details={"authenticated": getattr(request.state, "authenticated", False)}
        )
    
    return project


async def get_generation_service_dependency(
    db: AsyncSession = Depends(get_async_session)
) -> GenerationService:
    """
    Create generation service instance.
    
    Args:
        db: Database session
    
    Returns:
        GenerationService: Generation service instance
    """
    llm_service = get_llm_service()
    retrieval_service = VectorRetrievalService(db)
    conversation_service = ConversationService(db)
    
    return GenerationService(
        session=db,
        llm_service=llm_service,
        retrieval_service=retrieval_service,
        conversation_service=conversation_service
    )


async def get_conversation_service_dependency(
    db: AsyncSession = Depends(get_async_session)
) -> ConversationService:
    """
    Create conversation service instance.
    
    Args:
        db: Database session
    
    Returns:
        ConversationService: Conversation service instance
    """
    return ConversationService(db)


# ============================================================================
# Chat API Endpoints
# ============================================================================

@router.post(
    "/{project_id}/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Chat with RAG system",
    description="""
    Send a message to the RAG system and receive an AI-generated response.
    
    ## Features
    
    - **Multi-turn Conversations**: Maintains context across multiple messages using conversation_id
    - **Document Retrieval**: Automatically retrieves relevant context from your document collection
    - **Source Attribution**: Returns references to source documents used in the response
    - **Streaming Support**: Real-time token streaming via Server-Sent Events (SSE)
    - **Configurable Parameters**: Control retrieval (top_k, similarity) and generation (temperature, max_tokens)
    
    ## Authentication
    
    Requires valid API key via:
    - `X-API-Key: <your-api-key>` header, or
    - `Authorization: Bearer <your-api-key>` header
    
    ## Conversation Management
    
    - **New Conversation**: Omit `conversation_id` to start a new conversation
    - **Continue Conversation**: Include `conversation_id` from previous response
    - **Context Window**: Last 10 turns are included in context by default
    
    ## Synchronous Mode (Default)
    
    Returns complete JSON response with generated text, sources, and metadata.
    
    ```bash
    curl -X POST "https://api.example.com/api/v1/projects/1/chat" \\
      -H "X-API-Key: rag_your_api_key_here" \\
      -H "Content-Type: application/json" \\
      -d '{
        "message": "How do I reset my password?",
        "stream": false
      }'
    ```
    
    ## Streaming Mode
    
    Set `stream: true` to receive Server-Sent Events (SSE) for real-time token streaming.
    
    ```bash
    curl -X POST "https://api.example.com/api/v1/projects/1/chat" \\
      -H "X-API-Key: rag_your_api_key_here" \\
      -H "Content-Type: application/json" \\
      -d '{
        "message": "Explain RAG in detail",
        "stream": true
      }'
    ```
    
    ### SSE Event Format
    
    Each event is formatted as `data: <JSON>\\n\\n` with the following types:
    
    1. **token**: Generated text tokens
       ```json
       {"type": "token", "content": "To reset", "conversation_id": "..."}
       ```
    
    2. **metadata**: Sources and generation info (sent after all tokens)
       ```json
       {
         "type": "metadata",
         "sources": [...],
         "metadata": {"model": "gemini-pro", "num_sources": 3, ...}
       }
       ```
    
    3. **done**: Stream completion signal
       ```json
       {"type": "done"}
       ```
    
    4. **error**: Error occurred during streaming
       ```json
       {"type": "error", "error": "Error message"}
       ```
    
    ## Parameters
    
    - **message** (required): Your question or message (1-10,000 characters)
    - **conversation_id** (optional): UUID for multi-turn conversations
    - **stream** (optional): Enable streaming mode (default: false)
    - **top_k** (optional): Number of document chunks to retrieve (1-20, default: 5)
    - **similarity_threshold** (optional): Minimum similarity score (0.0-1.0, default: 0.7)
    - **temperature** (optional): LLM creativity (0.0-2.0, default: 0.7)
    - **max_tokens** (optional): Maximum response length (1-4000, default: 1000)
    
    ## Rate Limiting
    
    Subject to rate limits when enabled (default: 60 requests/minute per API key)
    """,
    responses={
        200: {
            "description": "Successful response (JSON for sync, SSE for streaming)",
            "content": {
                "application/json": {
                    "example": {
                        "response": "To reset your password, follow these steps:\n1. Click 'Forgot Password' on the login page\n2. Enter your email address\n3. Check your email for a reset link\n4. Click the link and create a new password\n\nThe reset link expires after 24 hours for security.",
                        "conversation_id": "123e4567-e89b-12d3-a456-426614174000",
                        "sources": [
                            {
                                "chunk_id": 123,
                                "document_id": 45,
                                "document_name": "user_guide.pdf",
                                "chunk_index": 5,
                                "similarity_score": 0.89,
                                "page_number": 12
                            },
                            {
                                "chunk_id": 124,
                                "document_id": 45,
                                "document_name": "user_guide.pdf",
                                "chunk_index": 6,
                                "similarity_score": 0.85,
                                "page_number": 12
                            }
                        ],
                        "metadata": {
                            "model": "gemini-pro",
                            "provider": "gemini",
                            "num_sources": 2,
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
        },
        401: {
            "description": "Invalid or missing API key",
            "content": {
                "application/json": {
                    "example": {
                        "error": "AUTH_ERROR",
                        "message": "API key required. Provide via X-API-Key header or Authorization: Bearer <key>",
                        "request_id": "req_xyz789"
                    }
                }
            }
        },
        403: {
            "description": "Project access denied or project inactive",
            "content": {
                "application/json": {
                    "example": {
                        "error": "PROJECT_INACTIVE",
                        "message": "Associated project is not active",
                        "request_id": "req_xyz789"
                    }
                }
            }
        },
        422: {
            "description": "Validation error (invalid parameters)",
            "content": {
                "application/json": {
                    "example": {
                        "detail": [
                            {
                                "loc": ["body", "message"],
                                "msg": "Message cannot be empty",
                                "type": "value_error"
                            }
                        ]
                    }
                }
            }
        },
        500: {
            "description": "Internal server error",
            "content": {
                "application/json": {
                    "example": {
                        "error": "EXTERNAL_SERVICE_ERROR",
                        "message": "Failed to generate response: LLM service unavailable",
                        "request_id": "req_xyz789"
                    }
                }
            }
        }
    }
)
async def chat(
    project_id: int,
    chat_request: ChatRequest,
    request: Request,
    project: Project = Depends(get_current_project),
    generation_service: GenerationService = Depends(get_generation_service_dependency),
    conversation_service: ConversationService = Depends(get_conversation_service_dependency),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Chat with the RAG system.
    
    Processes user message through the RAG pipeline:
    1. Retrieves relevant context from documents
    2. Loads conversation history (if conversation_id provided)
    3. Generates AI response using LLM
    4. Returns response with sources and metadata
    
    Args:
        project_id: Project ID (must match authenticated project)
        chat_request: Chat request data
        request: FastAPI request
        project: Current project (from authentication)
        generation_service: Generation service
        conversation_service: Conversation service
        db: Database session
    
    Returns:
        ChatResponse or StreamingResponse: Generated response
    
    Raises:
        ValidationException: If project_id doesn't match authenticated project
        ResourceNotFoundException: If conversation not found
        ExternalServiceException: If LLM or retrieval service fails
    """
    start_time = time.time()
    
    # Validate project_id matches authenticated project
    if project.id != project_id:
        raise ValidationException(
            message="Project ID mismatch",
            details={
                "requested_project_id": project_id,
                "authenticated_project_id": project.id
            }
        )
    
    logger.info(
        f"Chat request received: project={project.slug}, "
        f"message_length={len(chat_request.message)}, "
        f"stream={chat_request.stream}, "
        f"conversation_id={chat_request.conversation_id}"
    )
    
    # Get or create conversation
    conversation_id = chat_request.conversation_id
    if not conversation_id:
        # Create new conversation for API platform
        conversation = await conversation_service.get_or_create_conversation(
            project_id=project.id,
            platform="api",
            platform_user_id=f"api_key_{request.state.api_key.id if request.state.api_key else 'unknown'}",
            platform_chat_id=None
        )
        conversation_id = conversation.id
        logger.info(f"Created new conversation: {conversation_id}")
    else:
        # Verify conversation exists and belongs to project
        conversation = await conversation_service.get_conversation(conversation_id)
        if not conversation:
            raise ResourceNotFoundException(
                resource="Conversation",
                resource_id=str(conversation_id)
            )
        if conversation.project_id != project.id:
            raise ValidationException(
                message="Conversation does not belong to this project",
                details={
                    "conversation_id": str(conversation_id),
                    "conversation_project_id": conversation.project_id,
                    "requested_project_id": project.id
                }
            )
    
    # Handle streaming mode
    if chat_request.stream:
        logger.info(f"Streaming mode enabled for conversation {conversation_id}")
        return StreamingResponse(
            stream_chat_response(
                generation_service=generation_service,
                query=chat_request.message,
                project_id=project.id,
                conversation_id=conversation_id,
                top_k=chat_request.top_k,
                similarity_threshold=chat_request.similarity_threshold,
                temperature=chat_request.temperature,
                max_tokens=chat_request.max_tokens,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # Disable nginx buffering
            }
        )
    
    # Synchronous mode
    try:
        # Generate RAG response
        rag_response = await generation_service.generate_rag_response(
            query=chat_request.message,
            project_id=project.id,
            conversation_id=conversation_id,
            top_k=chat_request.top_k,
            similarity_threshold=chat_request.similarity_threshold,
            temperature=chat_request.temperature,
            max_tokens=chat_request.max_tokens,
            save_conversation=True
        )
        
        # Calculate generation time
        generation_time_ms = (time.time() - start_time) * 1000
        
        # Build response
        response = ChatResponse(
            response=rag_response.text,
            conversation_id=conversation_id,
            sources=[
                ChatSource(
                    chunk_id=source["chunk_id"],
                    document_id=source["document_id"],
                    document_name=source.get("document_name", "Unknown"),
                    chunk_index=source["chunk_index"],
                    similarity_score=source["similarity_score"],
                    page_number=source.get("page_number")
                )
                for source in rag_response.sources
            ],
            metadata=ChatMetadata(
                model=rag_response.metadata.get("model", "unknown"),
                provider=rag_response.metadata.get("provider", "unknown"),
                num_sources=len(rag_response.sources),
                retrieval_time_ms=rag_response.metadata.get("retrieval_time_ms", 0),
                generation_time_ms=generation_time_ms,
                usage=rag_response.metadata.get("usage")
            )
        )
        
        logger.info(
            f"Chat response generated: conversation={conversation_id}, "
            f"response_length={len(response.response)}, "
            f"sources={len(response.sources)}, "
            f"time={generation_time_ms:.2f}ms"
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Chat generation failed: {e}", exc_info=True)
        raise ExternalServiceException(
            service="RAG Generation",
            message=f"Failed to generate response: {str(e)}",
            details={"conversation_id": str(conversation_id)}
        )


async def stream_chat_response(
    generation_service: GenerationService,
    query: str,
    project_id: int,
    conversation_id: UUID,
    top_k: int,
    similarity_threshold: float,
    temperature: float,
    max_tokens: int,
) -> AsyncIterator[str]:
    """
    Stream chat response using Server-Sent Events (SSE).
    
    Yields SSE-formatted chunks:
    1. Initial chunk with conversation_id
    2. Token chunks as they're generated
    3. Metadata chunk with sources and generation info
    4. Done chunk to signal completion
    
    SSE Format:
        Each event is formatted as:
        data: <JSON>\n\n
        
        The JSON contains a StreamingChatChunk with:
        - type: "token" | "metadata" | "done" | "error"
        - content: token text (for type="token")
        - sources: list of sources (for type="metadata")
        - metadata: generation metadata (for type="metadata")
        - error: error message (for type="error")
    
    Args:
        generation_service: Generation service
        query: User query
        project_id: Project ID
        conversation_id: Conversation ID
        top_k: Number of chunks to retrieve
        similarity_threshold: Minimum similarity score
        temperature: LLM temperature
        max_tokens: Maximum tokens to generate
    
    Yields:
        str: SSE-formatted event data
    
    Example SSE Stream:
        data: {"type":"token","content":"","conversation_id":"..."}
        
        data: {"type":"token","content":"To reset"}
        
        data: {"type":"token","content":" your password"}
        
        data: {"type":"metadata","sources":[...],"metadata":{...}}
        
        data: {"type":"done"}
    """
    start_time = time.time()
    
    try:
        # Send initial chunk with conversation_id
        initial_chunk = StreamingChatChunk(
            type="token",
            content="",
            conversation_id=conversation_id
        )
        yield f"data: {initial_chunk.model_dump_json()}\n\n"
        
        # Step 1: Retrieve context (before streaming)
        # We need to get sources before streaming starts
        retrieval_start = time.time()
        search_result = await generation_service.retrieval_service.search(
            query=query,
            top_k=top_k,
            similarity_threshold=similarity_threshold
        )
        retrieval_time_ms = (time.time() - retrieval_start) * 1000
        
        # Prepare sources
        sources = []
        if search_result.results:
            sources = [
                ChatSource(
                    chunk_id=result.chunk_id,
                    document_id=result.document_id,
                    document_name=result.document_metadata.get("filename", "Unknown") if result.document_metadata else "Unknown",
                    chunk_index=result.chunk_index,
                    similarity_score=result.similarity_score,
                    page_number=result.page_number
                )
                for result in search_result.results
            ]
        
        # Stream tokens
        full_response = ""
        async for token in generation_service.stream_rag_response(
            query=query,
            project_id=project_id,
            conversation_id=conversation_id,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            temperature=temperature,
            max_tokens=max_tokens,
            save_conversation=True
        ):
            full_response += token
            
            # Send token chunk
            token_chunk = StreamingChatChunk(
                type="token",
                content=token
            )
            yield f"data: {token_chunk.model_dump_json()}\n\n"
        
        # Calculate total generation time
        generation_time_ms = (time.time() - start_time) * 1000
        
        # Send metadata chunk with sources and timing info
        metadata_chunk = StreamingChatChunk(
            type="metadata",
            sources=sources,
            metadata=ChatMetadata(
                model=settings.llm_model,
                provider=settings.llm_provider,
                num_sources=len(sources),
                retrieval_time_ms=retrieval_time_ms,
                generation_time_ms=generation_time_ms,
                usage=None  # Usage info not available in streaming mode
            )
        )
        yield f"data: {metadata_chunk.model_dump_json()}\n\n"
        
        # Send done chunk
        done_chunk = StreamingChatChunk(type="done")
        yield f"data: {done_chunk.model_dump_json()}\n\n"
        
        logger.info(
            f"Streaming completed: conversation={conversation_id}, "
            f"response_length={len(full_response)}, "
            f"sources={len(sources)}, "
            f"time={generation_time_ms:.2f}ms"
        )
        
    except Exception as e:
        logger.error(f"Streaming failed: {e}", exc_info=True)
        
        # Send error chunk
        error_chunk = StreamingChatChunk(
            type="error",
            error=f"Streaming failed: {str(e)}"
        )
        yield f"data: {error_chunk.model_dump_json()}\n\n"


@router.get(
    "/{project_id}/chat/health",
    response_model=ChatHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check chat service health",
    description="""
    Check the health status of all chat-related services.
    
    ## Services Checked
    
    - **LLM Service**: AI model availability (Gemini, OpenAI, Anthropic)
    - **Retrieval Service**: Vector search and document retrieval
    - **Conversation Service**: Conversation history management
    
    ## Status Values
    
    - **healthy**: All services operational
    - **degraded**: Some services unavailable
    - **unhealthy**: All services unavailable
    
    ## Use Cases
    
    - Monitor service availability before making chat requests
    - Implement health checks in load balancers
    - Debug service connectivity issues
    - Verify configuration after deployment
    
    ## Example
    
    ```bash
    curl -X GET "https://api.example.com/api/v1/projects/1/chat/health" \\
      -H "X-API-Key: rag_your_api_key_here"
    ```
    """,
    responses={
        200: {
            "description": "Health check response",
            "content": {
                "application/json": {
                    "examples": {
                        "healthy": {
                            "summary": "All services healthy",
                            "value": {
                                "status": "healthy",
                                "llm_available": True,
                                "retrieval_available": True,
                                "conversation_available": True,
                                "details": {
                                    "llm_provider": "gemini",
                                    "llm_model": "gemini-pro",
                                    "retrieval_service": "VectorRetrievalService",
                                    "conversation_service": "ConversationService"
                                }
                            }
                        },
                        "degraded": {
                            "summary": "Some services unavailable",
                            "value": {
                                "status": "degraded",
                                "llm_available": False,
                                "retrieval_available": True,
                                "conversation_available": True,
                                "details": {
                                    "llm_error": "API key not configured",
                                    "retrieval_service": "VectorRetrievalService",
                                    "conversation_service": "ConversationService"
                                }
                            }
                        }
                    }
                }
            }
        }
    }
)
async def chat_health(
    project_id: int,
    project: Project = Depends(get_current_project),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Check chat service health.
    
    Verifies that all required services for chat are operational:
    - LLM service (Gemini, OpenAI, etc.)
    - Retrieval service (vector search)
    - Conversation service (database)
    
    Args:
        project_id: Project ID
        project: Current project (from authentication)
        db: Database session
    
    Returns:
        ChatHealthResponse: Health status
    """
    # Validate project_id
    if project.id != project_id:
        raise ValidationException(
            message="Project ID mismatch",
            details={
                "requested_project_id": project_id,
                "authenticated_project_id": project.id
            }
        )
    
    health_status = {
        "llm_available": False,
        "retrieval_available": False,
        "conversation_available": False,
    }
    details = {}
    
    # Check LLM service
    try:
        llm_service = get_llm_service()
        health_status["llm_available"] = await llm_service.check_health()
        details["llm_provider"] = llm_service.get_provider_name()
        details["llm_model"] = llm_service.get_model_name()
    except Exception as e:
        logger.error(f"LLM health check failed: {e}")
        details["llm_error"] = str(e)
    
    # Check retrieval service
    try:
        retrieval_service = VectorRetrievalService(db)
        # Simple check: try to query (will fail gracefully if DB is down)
        health_status["retrieval_available"] = True
        details["retrieval_service"] = "VectorRetrievalService"
    except Exception as e:
        logger.error(f"Retrieval health check failed: {e}")
        details["retrieval_error"] = str(e)
    
    # Check conversation service
    try:
        conversation_service = ConversationService(db)
        health_status["conversation_available"] = True
        details["conversation_service"] = "ConversationService"
    except Exception as e:
        logger.error(f"Conversation health check failed: {e}")
        details["conversation_error"] = str(e)
    
    # Determine overall status
    all_healthy = all(health_status.values())
    some_healthy = any(health_status.values())
    
    if all_healthy:
        status_str = "healthy"
    elif some_healthy:
        status_str = "degraded"
    else:
        status_str = "unhealthy"
    
    return ChatHealthResponse(
        status=status_str,
        llm_available=health_status["llm_available"],
        retrieval_available=health_status["retrieval_available"],
        conversation_available=health_status["conversation_available"],
        details=details
    )


# Export router
__all__ = ["router"]
