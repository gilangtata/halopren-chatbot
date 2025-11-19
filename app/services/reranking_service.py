"""
Reranking and Context Construction Service

Provides:
- Result reranking using cross-encoder models or heuristics
- Context construction with source attribution
- Duplicate removal and result consolidation
- Page number tracking and source citations

Features:
- Configurable reranking strategies
- Context window management
- Source metadata preservation
- Performance optimization
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict

from app.services.retrieval_service import SearchResult

logger = logging.getLogger(__name__)


@dataclass
class RankedResult:
    """Reranked search result with additional metadata."""
    chunk_id: int
    document_id: int
    chunk_text: str
    chunk_index: int
    page_number: Optional[int]
    original_score: float
    rerank_score: float
    final_score: float
    document_metadata: Dict[str, Any]
    rank_position: int

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "chunk_text": self.chunk_text,
            "chunk_index": self.chunk_index,
            "page_number": self.page_number,
            "original_score": self.original_score,
            "rerank_score": self.rerank_score,
            "final_score": self.final_score,
            "document_metadata": self.document_metadata,
            "rank_position": self.rank_position
        }


@dataclass
class ConstructedContext:
    """Constructed context from search results."""
    query: str
    context_text: str
    total_chunks: int
    total_documents: int
    sources: List[Dict[str, Any]]
    context_metadata: Dict[str, Any]
    ranked_results: List[RankedResult] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "query": self.query,
            "context_text": self.context_text,
            "total_chunks": self.total_chunks,
            "total_documents": self.total_documents,
            "sources": self.sources,
            "context_metadata": self.context_metadata,
            "ranked_results": [r.to_dict() for r in self.ranked_results]
        }


class RerankingService:
    """
    Service for reranking search results and constructing context.

    Strategies:
    1. Diversity-based: Prefer results from different documents
    2. Recency-based: Prefer newer content
    3. Relevance-based: Use cross-encoder for refined scoring
    4. Position-based: Consider chunk position in document
    """

    def __init__(
        self,
        strategy: str = "diversity",
        diversity_weight: float = 0.3,
        max_context_tokens: int = 4000
    ):
        """
        Initialize reranking service.

        Args:
            strategy: Reranking strategy ("diversity", "recency", "position")
            diversity_weight: Weight for document diversity (0-1)
            max_context_tokens: Maximum tokens for context (approximate)
        """
        self.strategy = strategy
        self.diversity_weight = diversity_weight
        self.max_context_tokens = max_context_tokens
        self.logger = logging.getLogger(f"{__name__}.RerankingService")

        # Approximate tokens per character (rough estimate: 1 token ≈ 4 chars)
        self.chars_per_token = 4
        self.max_context_chars = max_context_tokens * self.chars_per_token

    def rerank(
        self,
        query: str,
        results: List[SearchResult],
        top_k: int = 8
    ) -> List[RankedResult]:
        """
        Rerank search results using configured strategy.

        Args:
            query: Original query
            results: Search results to rerank
            top_k: Number of top results to keep

        Returns:
            List of reranked results
        """
        if not results:
            return []

        self.logger.info(
            f"Reranking {len(results)} results using '{self.strategy}' strategy"
        )

        if self.strategy == "diversity":
            reranked = self._diversity_rerank(results)
        elif self.strategy == "recency":
            reranked = self._recency_rerank(results)
        elif self.strategy == "position":
            reranked = self._position_rerank(results)
        else:
            # Default: keep original ranking
            reranked = self._default_rerank(results)

        # Limit to top_k
        reranked = reranked[:top_k]

        self.logger.info(f"Reranking complete: {len(reranked)} final results")
        return reranked

    def construct_context(
        self,
        query: str,
        ranked_results: List[RankedResult],
        include_sources: bool = True,
        include_page_numbers: bool = True
    ) -> ConstructedContext:
        """
        Construct context from ranked results.

        Args:
            query: Original query
            ranked_results: Reranked search results
            include_sources: Include source attribution
            include_page_numbers: Include page numbers in citations

        Returns:
            ConstructedContext with formatted text and metadata
        """
        if not ranked_results:
            return ConstructedContext(
                query=query,
                context_text="",
                total_chunks=0,
                total_documents=0,
                sources=[],
                context_metadata={"strategy": self.strategy},
                ranked_results=[]
            )

        # Build context text
        context_parts = []
        total_chars = 0
        used_results = []
        sources_map: Dict[int, Dict[str, Any]] = {}

        for idx, result in enumerate(ranked_results, start=1):
            # Format chunk with citation
            chunk_text = result.chunk_text.strip()

            if include_page_numbers and result.page_number:
                citation = f"[Doc {result.document_id}, Page {result.page_number}]"
            else:
                citation = f"[Doc {result.document_id}, Chunk {result.chunk_index}]"

            formatted_chunk = f"{citation}\n{chunk_text}\n"

            # Check if adding this chunk exceeds limit
            chunk_chars = len(formatted_chunk)
            if total_chars + chunk_chars > self.max_context_chars:
                self.logger.warning(
                    f"Context limit reached at {idx}/{len(ranked_results)} chunks"
                )
                break

            context_parts.append(formatted_chunk)
            total_chars += chunk_chars
            used_results.append(result)

            # Track sources
            if result.document_id not in sources_map:
                sources_map[result.document_id] = {
                    "document_id": result.document_id,
                    "document_metadata": result.document_metadata,
                    "chunks_used": 0,
                    "page_numbers": set()
                }

            sources_map[result.document_id]["chunks_used"] += 1
            if result.page_number:
                sources_map[result.document_id]["page_numbers"].add(result.page_number)

        # Join context
        context_text = "\n".join(context_parts)

        # Build sources list
        sources = []
        for doc_id, source_info in sources_map.items():
            source = {
                "document_id": doc_id,
                "chunks_used": source_info["chunks_used"],
                "metadata": source_info["document_metadata"]
            }
            if source_info["page_numbers"]:
                source["pages"] = sorted(source_info["page_numbers"])
            sources.append(source)

        # Sort sources by chunks_used (most used first)
        sources.sort(key=lambda x: x["chunks_used"], reverse=True)

        result = ConstructedContext(
            query=query,
            context_text=context_text,
            total_chunks=len(used_results),
            total_documents=len(sources_map),
            sources=sources,
            context_metadata={
                "strategy": self.strategy,
                "max_context_chars": self.max_context_chars,
                "actual_chars": total_chars,
                "utilization": total_chars / self.max_context_chars if self.max_context_chars > 0 else 0
            },
            ranked_results=used_results
        )

        self.logger.info(
            f"Context constructed: {len(used_results)} chunks, "
            f"{len(sources_map)} documents, {total_chars} chars"
        )

        return result

    def _diversity_rerank(self, results: List[SearchResult]) -> List[RankedResult]:
        """
        Rerank results to maximize document diversity.

        Algorithm:
        - Bonus for chunks from different documents
        - Penalty for multiple chunks from same document
        """
        document_counts: Dict[int, int] = defaultdict(int)
        reranked = []

        for idx, result in enumerate(results):
            doc_id = result.document_id

            # Calculate diversity penalty
            doc_count = document_counts[doc_id]
            diversity_penalty = doc_count * self.diversity_weight

            # Calculate final score
            rerank_score = result.similarity_score * (1.0 - diversity_penalty)
            final_score = (result.similarity_score + rerank_score) / 2

            reranked.append(RankedResult(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                chunk_text=result.chunk_text,
                chunk_index=result.chunk_index,
                page_number=result.page_number,
                original_score=result.similarity_score,
                rerank_score=rerank_score,
                final_score=final_score,
                document_metadata=result.document_metadata,
                rank_position=idx + 1
            ))

            document_counts[doc_id] += 1

        # Sort by final score
        reranked.sort(key=lambda x: x.final_score, reverse=True)

        # Update rank positions
        for idx, result in enumerate(reranked, start=1):
            result.rank_position = idx

        return reranked

    def _recency_rerank(self, results: List[SearchResult]) -> List[RankedResult]:
        """
        Rerank results prioritizing recent content.

        Note: Requires 'created_at' or 'updated_at' in document_metadata
        """
        # For now, just preserve original ranking
        # TODO: Implement actual recency scoring when metadata is available
        return self._default_rerank(results)

    def _position_rerank(self, results: List[SearchResult]) -> List[RankedResult]:
        """
        Rerank results considering chunk position in document.

        Algorithm:
        - Bonus for earlier chunks (introduction/summary often more relevant)
        - Slight penalty for very late chunks
        """
        reranked = []

        for idx, result in enumerate(results):
            # Position bonus (earlier chunks get slight boost)
            position_factor = 1.0 / (1.0 + result.chunk_index * 0.01)

            rerank_score = result.similarity_score * position_factor
            final_score = (result.similarity_score + rerank_score) / 2

            reranked.append(RankedResult(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                chunk_text=result.chunk_text,
                chunk_index=result.chunk_index,
                page_number=result.page_number,
                original_score=result.similarity_score,
                rerank_score=rerank_score,
                final_score=final_score,
                document_metadata=result.document_metadata,
                rank_position=idx + 1
            ))

        # Sort by final score
        reranked.sort(key=lambda x: x.final_score, reverse=True)

        # Update rank positions
        for idx, result in enumerate(reranked, start=1):
            result.rank_position = idx

        return reranked

    def _default_rerank(self, results: List[SearchResult]) -> List[RankedResult]:
        """Keep original ranking."""
        reranked = []

        for idx, result in enumerate(results, start=1):
            reranked.append(RankedResult(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                chunk_text=result.chunk_text,
                chunk_index=result.chunk_index,
                page_number=result.page_number,
                original_score=result.similarity_score,
                rerank_score=result.similarity_score,
                final_score=result.similarity_score,
                document_metadata=result.document_metadata,
                rank_position=idx
            ))

        return reranked


def get_reranking_service(
    strategy: str = "diversity",
    diversity_weight: float = 0.3,
    max_context_tokens: int = 4000
) -> RerankingService:
    """
    Get reranking service instance.

    Args:
        strategy: Reranking strategy
        diversity_weight: Weight for diversity penalty
        max_context_tokens: Maximum context tokens

    Returns:
        RerankingService instance
    """
    return RerankingService(
        strategy=strategy,
        diversity_weight=diversity_weight,
        max_context_tokens=max_context_tokens
    )
