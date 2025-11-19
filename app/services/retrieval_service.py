"""
Vector Similarity Search and Retrieval Service (NO CACHE VERSION)

Provides direct vector-based document retrieval using pgvector.
All caching removed for minimal system complexity.

Features:
- Direct query embedding generation (no cache)
- Top-K vector similarity search with HNSW indexing
- Configurable similarity thresholds
- Result ranking and filtering
- Direct database queries only
"""

import logging
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.embeddings import EmbeddingService, get_embedding_service
from app.repositories.document_repository import ChunkRepository
from app.models.document import DocumentChunk

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Single search result with chunk and metadata."""
    chunk_id: int
    document_id: int
    chunk_text: str
    chunk_index: int
    page_number: Optional[int]
    similarity_score: float
    document_metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "chunk_text": self.chunk_text,
            "chunk_index": self.chunk_index,
            "page_number": self.page_number,
            "similarity_score": self.similarity_score,
            "document_metadata": self.document_metadata
        }


@dataclass
class VectorSearchResult:
    """Complete vector search result with metadata."""
    query: str
    results: List[SearchResult]
    total_results: int
    processing_time_ms: float
    search_metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "query": self.query,
            "results": [r.to_dict() for r in self.results],
            "total_results": self.total_results,
            "processing_time_ms": self.processing_time_ms,
            "search_metadata": self.search_metadata
        }


class VectorRetrievalService:
    """
    Service for vector-based similarity search using pgvector.

    Handles direct query embedding generation and vector retrieval
    without any caching layer.
    """

    def __init__(
        self,
        session: AsyncSession,
        embedding_service: Optional[EmbeddingService] = None
    ):
        """
        Initialize retrieval service.

        Args:
            session: Database session
            embedding_service: Embedding service (creates default if not provided)
        """
        self.session = session
        self.embedding_service = embedding_service or get_embedding_service()
        self.chunk_repo = ChunkRepository(session)
        self.logger = logging.getLogger(__name__)

    async def search(
        self,
        query: str,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        document_id: Optional[int] = None
    ) -> VectorSearchResult:
        """
        Search for similar document chunks using vector similarity.

        Direct database query without any caching layer.

        Args:
            query: Search query text
            top_k: Maximum number of results to return
            similarity_threshold: Minimum similarity score (0-1)
            document_id: Optional document ID to filter results

        Returns:
            VectorSearchResult with similar chunks and metadata
        """
        start_time = time.time()

        try:
            self.logger.info(f"Starting vector search for query: '{query[:100]}...'")

            # Generate embedding for the query (always fresh)
            self.logger.debug("Generating query embedding")
            embedding_result = self.embedding_service.generate_embedding(query)
            query_vector = np.array(embedding_result.embedding)

            # Perform vector similarity search in database
            self.logger.debug(f"Searching for top {top_k} similar chunks")
            similar_chunks = await self.chunk_repo.find_similar_chunks(
                query_vector=query_vector,
                limit=top_k,
                similarity_threshold=similarity_threshold,
                document_id=document_id
            )

            # Convert database results to SearchResult objects
            search_results = []
            for chunk in similar_chunks:
                result = SearchResult(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    chunk_text=chunk.chunk_text,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    similarity_score=chunk.similarity_score or 0.0,
                    document_metadata=chunk.document.document_metadata if chunk.document else {}
                )
                search_results.append(result)

            # Calculate processing time
            processing_time_ms = (time.time() - start_time) * 1000

            # Create result object
            result = VectorSearchResult(
                query=query,
                results=search_results,
                total_results=len(search_results),
                processing_time_ms=processing_time_ms,
                search_metadata={
                    "similarity_threshold": similarity_threshold,
                    "top_k_requested": top_k,
                    "embedding_model": self.embedding_service.model_name,
                    "vector_dimensions": len(query_vector),
                    "database_query_time_ms": processing_time_ms,
                    "cache_hit": False  # Always false - no caching
                }
            )

            self.logger.info(
                f"Vector search completed: {len(search_results)} results "
                f"in {processing_time_ms:.2f}ms"
            )

            return result

        except Exception as e:
            processing_time_ms = (time.time() - start_time) * 1000
            self.logger.error(
                f"Vector search failed after {processing_time_ms:.2f}ms: {str(e)}",
                exc_info=True
            )
            # Return empty result on error
            return VectorSearchResult(
                query=query,
                results=[],
                total_results=0,
                processing_time_ms=processing_time_ms,
                search_metadata={
                    "error": str(e),
                    "similarity_threshold": similarity_threshold,
                    "top_k_requested": top_k,
                    "cache_hit": False
                }
            )

    async def search_by_document_id(
        self,
        document_id: int,
        chunk_limit: Optional[int] = None
    ) -> List[SearchResult]:
        """
        Search all chunks from a specific document.

        Args:
            document_id: Document ID to search
            chunk_limit: Optional limit on number of chunks

        Returns:
            List of SearchResult objects
        """
        try:
            self.logger.info(f"Searching chunks for document ID: {document_id}")

            # Get chunks from database
            chunks = await self.chunk_repo.get_chunks_by_document_id(
                document_id=document_id,
                limit=chunk_limit
            )

            # Convert to SearchResult objects
            results = []
            for chunk in chunks:
                result = SearchResult(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    chunk_text=chunk.chunk_text,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    similarity_score=1.0,  # Perfect match for document search
                    document_metadata=chunk.document.document_metadata if chunk.document else {}
                )
                results.append(result)

            self.logger.info(f"Found {len(results)} chunks for document {document_id}")
            return results

        except Exception as e:
            self.logger.error(f"Document search failed: {str(e)}", exc_info=True)
            return []

    async def get_chunk_by_id(
        self,
        chunk_id: int
    ) -> Optional[SearchResult]:
        """
        Get a specific chunk by ID.

        Args:
            chunk_id: Chunk ID to retrieve

        Returns:
            SearchResult object or None if not found
        """
        try:
            self.logger.debug(f"Retrieving chunk ID: {chunk_id}")

            # Get chunk from database
            chunk = await self.chunk_repo.get_chunk_by_id(chunk_id)
            if not chunk:
                self.logger.warning(f"Chunk {chunk_id} not found")
                return None

            # Convert to SearchResult
            result = SearchResult(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                chunk_text=chunk.chunk_text,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                similarity_score=1.0,
                document_metadata=chunk.document.document_metadata if chunk.document else {}
            )

            self.logger.debug(f"Retrieved chunk {chunk_id} successfully")
            return result

        except Exception as e:
            self.logger.error(f"Chunk retrieval failed: {str(e)}", exc_info=True)
            return None


# Factory function for dependency injection
def get_retrieval_service(session: AsyncSession) -> VectorRetrievalService:
    """Create retrieval service instance."""
    return VectorRetrievalService(session=session)