"""
Hybrid Search Service combining Vector and BM25 Keyword Search

Implements hybrid retrieval strategy combining:
- Semantic search (vector similarity with pgvector)
- Keyword search (BM25 algorithm)
- Result fusion using Reciprocal Rank Fusion (RRF)

Features:
- Configurable search weights
- BM25 keyword matching
- Result deduplication and ranking
- Performance optimization with concurrent execution
"""

import logging
import asyncio
import time
from typing import List, Dict, Any, Optional, Set
from dataclasses import dataclass
from collections import defaultdict

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from rank_bm25 import BM25Okapi

from app.services.retrieval_service import (
    VectorRetrievalService,
    SearchResult,
    VectorSearchResult
)
from app.models.document import DocumentChunk
from app.repositories.document_repository import ChunkRepository

logger = logging.getLogger(__name__)


@dataclass
class HybridSearchResult:
    """Hybrid search result combining vector and keyword search."""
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


class HybridSearchService:
    """
    Hybrid search service combining vector and keyword-based retrieval.

    Uses Reciprocal Rank Fusion (RRF) to combine results from:
    1. Vector similarity search (semantic)
    2. BM25 keyword search (lexical)
    """

    def __init__(
        self,
        session: AsyncSession,
        vector_service: Optional[VectorRetrievalService] = None,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
        rrf_k: int = 60
    ):
        """
        Initialize hybrid search service.

        Args:
            session: Database session
            vector_service: Vector retrieval service
            vector_weight: Weight for vector search results (0-1)
            keyword_weight: Weight for keyword search results (0-1)
            rrf_k: RRF parameter (typically 60)
        """
        self.session = session
        self.vector_service = vector_service or VectorRetrievalService(session)
        self.chunk_repo = ChunkRepository(session)
        self.logger = logging.getLogger(f"{__name__}.HybridSearchService")

        # Validate weights
        if not (0 <= vector_weight <= 1 and 0 <= keyword_weight <= 1):
            raise ValueError("Weights must be between 0 and 1")

        # Normalize weights to sum to 1
        total_weight = vector_weight + keyword_weight
        self.vector_weight = vector_weight / total_weight if total_weight > 0 else 0.7
        self.keyword_weight = keyword_weight / total_weight if total_weight > 0 else 0.3

        self.rrf_k = rrf_k

    async def hybrid_search(
        self,
        query: str,
        top_k: int = 10,
        vector_top_k: Optional[int] = None,
        keyword_top_k: Optional[int] = None,
        similarity_threshold: float = 0.3,
        document_id: Optional[int] = None,
        enable_vector: bool = True,
        enable_keyword: bool = True
    ) -> HybridSearchResult:
        """
        Perform hybrid search combining vector and keyword methods.

        Args:
            query: Search query text
            top_k: Number of final results to return
            vector_top_k: Number of results from vector search (default: 2*top_k)
            keyword_top_k: Number of results from keyword search (default: 2*top_k)
            similarity_threshold: Minimum similarity for vector search
            document_id: Optional filter by document
            enable_vector: Enable vector search
            enable_keyword: Enable keyword/BM25 search

        Returns:
            HybridSearchResult with fused results
        """
        start_time = time.time()

        # Set defaults
        vector_top_k = vector_top_k or min(top_k * 2, 50)
        keyword_top_k = keyword_top_k or min(top_k * 2, 50)

        self.logger.info(
            f"Hybrid search: '{query[:50]}...' "
            f"(vector={enable_vector}, keyword={enable_keyword})"
        )

        # Perform searches concurrently
        vector_results = None
        keyword_results = None

        if enable_vector and enable_keyword:
            vector_task = self._vector_search(
                query, vector_top_k, similarity_threshold, document_id
            )
            keyword_task = self._keyword_search(
                query, keyword_top_k, document_id
            )
            vector_results, keyword_results = await asyncio.gather(
                vector_task, keyword_task
            )
        elif enable_vector:
            vector_results = await self._vector_search(
                query, vector_top_k, similarity_threshold, document_id
            )
        elif enable_keyword:
            keyword_results = await self._keyword_search(
                query, keyword_top_k, document_id
            )
        else:
            raise ValueError("At least one search method must be enabled")

        # Fuse results using RRF
        fused_results = self._reciprocal_rank_fusion(
            vector_results or [],
            keyword_results or [],
            top_k=top_k
        )

        processing_time_ms = (time.time() - start_time) * 1000

        result = HybridSearchResult(
            query=query,
            results=fused_results,
            total_results=len(fused_results),
            processing_time_ms=processing_time_ms,
            search_metadata={
                "top_k": top_k,
                "vector_enabled": enable_vector,
                "keyword_enabled": enable_keyword,
                "vector_results": len(vector_results) if vector_results else 0,
                "keyword_results": len(keyword_results) if keyword_results else 0,
                "vector_weight": self.vector_weight,
                "keyword_weight": self.keyword_weight,
                "rrf_k": self.rrf_k
            }
        )

        self.logger.info(
            f"Hybrid search complete: {len(fused_results)} results "
            f"in {processing_time_ms:.2f}ms"
        )

        return result

    async def _vector_search(
        self,
        query: str,
        top_k: int,
        similarity_threshold: float,
        document_id: Optional[int]
    ) -> List[SearchResult]:
        """Perform vector similarity search."""
        try:
            vector_result = await self.vector_service.search(
                query=query,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                document_id=document_id,
                use_cache=True
            )
            return vector_result.results
        except Exception as e:
            self.logger.error(f"Vector search failed: {e}")
            return []

    async def _keyword_search(
        self,
        query: str,
        top_k: int,
        document_id: Optional[int]
    ) -> List[SearchResult]:
        """
        Perform BM25 keyword search.

        Uses PostgreSQL full-text search as a proxy for BM25.
        For true BM25, consider using external search engines like Elasticsearch.
        """
        try:
            # Get all candidate chunks
            stmt = select(DocumentChunk)
            if document_id:
                stmt = stmt.where(DocumentChunk.document_id == document_id)

            result = await self.session.execute(stmt)
            all_chunks = result.scalars().all()

            if not all_chunks:
                return []

            # Prepare documents for BM25
            chunk_texts = [chunk.chunk_text for chunk in all_chunks]
            tokenized_corpus = [text.lower().split() for text in chunk_texts]

            # Initialize BM25
            bm25 = BM25Okapi(tokenized_corpus)

            # Tokenize query
            tokenized_query = query.lower().split()

            # Get BM25 scores
            bm25_scores = bm25.get_scores(tokenized_query)

            # Create scored results
            scored_chunks = list(zip(all_chunks, bm25_scores))

            # Sort by score (descending) and filter top-K
            scored_chunks.sort(key=lambda x: x[1], reverse=True)
            top_chunks = scored_chunks[:top_k]

            # Convert to SearchResult objects
            keyword_results = []
            for chunk, score in top_chunks:
                if score > 0:  # Only include chunks with positive scores
                    keyword_results.append(SearchResult(
                        chunk_id=chunk.id,
                        document_id=chunk.document_id,
                        chunk_text=chunk.chunk_text,
                        chunk_index=chunk.chunk_index,
                        page_number=chunk.page_number,
                        similarity_score=float(score),
                        document_metadata=chunk.extra_metadata or {}
                    ))

            self.logger.debug(f"BM25 search: {len(keyword_results)} results")
            return keyword_results

        except Exception as e:
            self.logger.error(f"Keyword search failed: {e}")
            return []

    def _reciprocal_rank_fusion(
        self,
        vector_results: List[SearchResult],
        keyword_results: List[SearchResult],
        top_k: int
    ) -> List[SearchResult]:
        """
        Fuse results using Reciprocal Rank Fusion (RRF).

        RRF formula: RRF_score(d) = Σ 1/(k + rank(d))
        where k is typically 60 and rank starts from 1.

        Args:
            vector_results: Results from vector search
            keyword_results: Results from keyword/BM25 search
            top_k: Number of results to return

        Returns:
            Fused and re-ranked results
        """
        # Build RRF scores
        rrf_scores: Dict[int, float] = defaultdict(float)
        chunk_map: Dict[int, SearchResult] = {}

        # Add vector search contributions
        for rank, result in enumerate(vector_results, start=1):
            chunk_id = result.chunk_id
            rrf_scores[chunk_id] += self.vector_weight / (self.rrf_k + rank)
            chunk_map[chunk_id] = result

        # Add keyword search contributions
        for rank, result in enumerate(keyword_results, start=1):
            chunk_id = result.chunk_id
            rrf_scores[chunk_id] += self.keyword_weight / (self.rrf_k + rank)
            if chunk_id not in chunk_map:
                chunk_map[chunk_id] = result

        # Sort by RRF score
        sorted_chunk_ids = sorted(
            rrf_scores.keys(),
            key=lambda cid: rrf_scores[cid],
            reverse=True
        )

        # Build final results with updated scores
        fused_results = []
        for chunk_id in sorted_chunk_ids[:top_k]:
            result = chunk_map[chunk_id]
            # Update similarity score to RRF score for consistency
            result.similarity_score = rrf_scores[chunk_id]
            fused_results.append(result)

        return fused_results


def get_hybrid_search_service(
    session: AsyncSession,
    vector_service: Optional[VectorRetrievalService] = None,
    vector_weight: float = 0.7,
    keyword_weight: float = 0.3
) -> HybridSearchService:
    """
    Get hybrid search service instance.

    Args:
        session: Database session
        vector_service: Optional vector retrieval service
        vector_weight: Weight for vector results (default 0.7)
        keyword_weight: Weight for keyword results (default 0.3)

    Returns:
        HybridSearchService instance
    """
    return HybridSearchService(
        session=session,
        vector_service=vector_service,
        vector_weight=vector_weight,
        keyword_weight=keyword_weight
    )
