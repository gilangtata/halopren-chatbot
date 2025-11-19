"""
RAG (Retrieval-Augmented Generation) API Endpoints

Provides endpoints for:
- Document question answering
- Hybrid search (vector + keyword)
- Context retrieval
- RAG generation with source citations
"""

import logging
from typing import Optional, List
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.errors import (
    ResourceNotFoundException,
    ExternalServiceException,
    ProcessingException,
)
from app.api.dependencies import require_project
from app.services.retrieval_service import get_retrieval_service
from app.services.hybrid_search import get_hybrid_search_service
from app.services.reranking_service import get_reranking_service
from app.services.llm_service import get_llm_service
from app.services.post_processing import get_post_processing_service
from app.services.audit_service import get_audit_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["RAG"])


# Request/Response Models

class SearchRequest(BaseModel):
    """Search request."""
    query: str = Field(..., min_length=1, max_length=500, description="Search query")
    top_k: int = Field(10, ge=1, le=50, description="Number of results")
    document_id: Optional[int] = Field(None, description="Filter by document ID")
    use_hybrid: bool = Field(True, description="Use hybrid search (vector + BM25)")
    similarity_threshold: float = Field(0.3, ge=0.0, le=1.0, description="Similarity threshold")


class SearchResponse(BaseModel):
    """Search response."""
    query: str
    results: List[dict]
    total_results: int
    processing_time_ms: float
    search_type: str
    metadata: dict


class RAGRequest(BaseModel):
    """RAG generation request."""
    query: str = Field(..., min_length=1, max_length=500, description="User question")
    document_id: Optional[int] = Field(None, description="Filter by document ID")
    top_k: int = Field(8, ge=1, le=20, description="Number of chunks to retrieve")
    use_hybrid_search: bool = Field(True, description="Use hybrid search")
    rerank_strategy: str = Field("diversity", description="Reranking strategy")
    max_context_tokens: int = Field(4000, ge=1000, le=8000, description="Max context tokens")
    temperature: float = Field(0.7, ge=0.0, le=1.0, description="LLM temperature")


class RAGResponse(BaseModel):
    """RAG generation response."""
    query: str
    answer: str
    sources: List[dict]
    citations: List[dict]
    metadata: dict
    quality_score: float


# Endpoints

@router.post(
    "/search",
    response_model=SearchResponse,
    summary="Search documents",
    description="Search documents using vector similarity or hybrid search"
)
async def search_documents(
    request: SearchRequest,
    current_user: User = Depends(require_project),
    db: AsyncSession = Depends(get_async_session)
):
    """
    Search documents with vector or hybrid search.

    This endpoint retrieves relevant document chunks without generating
    an LLM response. Useful for preview or exploration.
    """
    try:
        if request.use_hybrid:
            # Use hybrid search
            search_service = get_hybrid_search_service(db)
            result = await search_service.hybrid_search(
                query=request.query,
                top_k=request.top_k,
                similarity_threshold=request.similarity_threshold,
                document_id=request.document_id,
                enable_vector=True,
                enable_keyword=True
            )
            search_type = "hybrid"
        else:
            # Use vector-only search
            retrieval_service = get_retrieval_service(db)
            result = await retrieval_service.search(
                query=request.query,
                top_k=request.top_k,
                similarity_threshold=request.similarity_threshold,
                document_id=request.document_id
            )
            search_type = "vector"

        # Audit log
        audit_service = get_audit_service(db)
        await audit_service.log_action(
            user_id=current_user.id,
            action="search_documents",
            resource_type="documents",
            details={
                "query": request.query,
                "search_type": search_type,
                "results_count": result.total_results
            }
        )

        return SearchResponse(
            query=result.query,
            results=[r.to_dict() for r in result.results],
            total_results=result.total_results,
            processing_time_ms=result.processing_time_ms,
            search_type=search_type,
            metadata=result.search_metadata
        )

    except ExternalServiceException:
        # Re-raise custom exceptions
        raise
    except Exception as e:
        logger.error(f"Search failed: {e}", exc_info=True)
        raise ExternalServiceException(
            service="Search",
            message=f"Search operation failed: {str(e)}",
            details={"query": request.query, "search_type": "hybrid" if request.use_hybrid else "vector"}
        )


@router.post(
    "/generate",
    response_model=RAGResponse,
    summary="Generate RAG answer",
    description="Generate answer using RAG (Retrieval-Augmented Generation)"
)
async def generate_rag_answer(
    request: RAGRequest,
    current_user: User = Depends(require_project),
    db: AsyncSession = Depends(get_async_session)
):
    """
    Generate answer using RAG pipeline.

    Steps:
    1. Retrieve relevant chunks (hybrid or vector search)
    2. Rerank results
    3. Construct context
    4. Generate LLM response
    5. Post-process and extract citations
    """
    try:
        logger.info(f"RAG request from user {current_user.id}: '{request.query[:50]}...'")

        # Step 1: Retrieve relevant chunks
        if request.use_hybrid_search:
            search_service = get_hybrid_search_service(db)
            search_result = await search_service.hybrid_search(
                query=request.query,
                top_k=request.top_k * 2,  # Get more for reranking
                similarity_threshold=0.3,
                document_id=request.document_id
            )
        else:
            retrieval_service = get_retrieval_service(db)
            search_result = await retrieval_service.search(
                query=request.query,
                top_k=request.top_k * 2,
                similarity_threshold=0.3,
                document_id=request.document_id
            )

        if not search_result.results:
            raise ResourceNotFoundException(
                resource="Documents",
                resource_id=f"query: {request.query[:50]}",
                details={
                    "query": request.query,
                    "message": "No relevant documents found for the query"
                }
            )

        # Step 2: Rerank results
        reranking_service = get_reranking_service(
            strategy=request.rerank_strategy,
            max_context_tokens=request.max_context_tokens
        )

        ranked_results = reranking_service.rerank(
            query=request.query,
            results=search_result.results,
            top_k=request.top_k
        )

        # Step 3: Construct context
        context_result = reranking_service.construct_context(
            query=request.query,
            ranked_results=ranked_results,
            include_sources=True,
            include_page_numbers=True
        )

        if not context_result.context_text:
            raise ProcessingException(
                message="Failed to construct context from documents",
                details={
                    "query": request.query,
                    "retrieved_chunks": len(search_result.results),
                    "ranked_chunks": len(ranked_results)
                }
            )

        # Step 4: Generate LLM response
        llm_service = get_llm_service()

        llm_response = await llm_service.generate_rag_response(
            query=request.query,
            context=context_result.context_text,
            system_instruction=None  # Use default
        )

        # Step 5: Post-process response
        post_processing = get_post_processing_service()

        processed_response = post_processing.process_response(
            llm_response=llm_response.text,
            sources=context_result.sources,
            query=request.query
        )

        # Audit log
        audit_service = get_audit_service(db)
        await audit_service.log_action(
            user_id=current_user.id,
            action="generate_rag_answer",
            resource_type="rag",
            details={
                "query": request.query,
                "sources_used": len(context_result.sources),
                "quality_score": processed_response.quality_score,
                "llm_model": llm_response.model
            }
        )

        logger.info(
            f"RAG generation complete: {len(processed_response.citations)} citations, "
            f"quality={processed_response.quality_score:.2f}"
        )

        return RAGResponse(
            query=request.query,
            answer=processed_response.processed_text,
            sources=processed_response.sources,
            citations=[c.to_dict() for c in processed_response.citations],
            metadata={
                "llm_model": llm_response.model,
                "llm_provider": llm_response.provider,
                "llm_usage": llm_response.usage,
                "retrieval_time_ms": search_result.processing_time_ms,
                "total_chunks_retrieved": search_result.total_results,
                "chunks_used": context_result.total_chunks,
                "documents_used": context_result.total_documents,
                "rerank_strategy": request.rerank_strategy,
                "context_metadata": context_result.context_metadata
            },
            quality_score=processed_response.quality_score
        )

    except (ResourceNotFoundException, ProcessingException, ExternalServiceException):
        # Re-raise custom exceptions
        raise
    except Exception as e:
        logger.error(f"RAG generation failed: {e}", exc_info=True)
        raise ExternalServiceException(
            service="RAG Pipeline",
            message=f"RAG generation pipeline failed: {str(e)}",
            details={
                "query": request.query,
                "stage": "unknown",
                "error_type": type(e).__name__
            }
        )


@router.get(
    "/health",
    summary="Check RAG service health",
    description="Check if RAG services are available"
)
async def check_rag_health():
    """Check RAG service health."""
    try:
        # Try to initialize services
        llm_service = get_llm_service()

        return {
            "status": "healthy",
            "services": {
                "llm": "available",
                "retrieval": "available",
                "reranking": "available",
                "post_processing": "available"
            },
            "llm_provider": llm_service.primary_config.provider,
            "llm_model": llm_service.primary_config.model
        }
    except Exception as e:
        logger.error(f"RAG health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e)
        }
