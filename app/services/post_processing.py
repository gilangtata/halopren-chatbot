"""
Post-Processing and Source Citation Service

Handles:
- LLM response formatting and cleanup
- Source citation extraction and validation
- Citation link generation
- Response quality checks
- Hallucination detection (basic)

Features:
- Citation format standardization
- Source verification against retrieved documents
- Response formatting for web display
- Metadata enrichment
"""

import logging
import re
from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Citation:
    """Extracted citation from LLM response."""
    document_id: int
    page_number: Optional[int]
    chunk_index: Optional[int]
    citation_text: str
    verified: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "document_id": self.document_id,
            "page_number": self.page_number,
            "chunk_index": self.chunk_index,
            "citation_text": self.citation_text,
            "verified": self.verified
        }


@dataclass
class ProcessedResponse:
    """Processed RAG response with citations."""
    original_text: str
    processed_text: str
    citations: List[Citation]
    sources: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    quality_score: float

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "text": self.processed_text,
            "citations": [c.to_dict() for c in self.citations],
            "sources": self.sources,
            "metadata": self.metadata,
            "quality_score": self.quality_score
        }


class PostProcessingService:
    """
    Service for post-processing RAG responses.

    Handles citation extraction, verification, and response formatting.
    """

    # Citation patterns to match
    CITATION_PATTERNS = [
        r'\[Doc\s+(\d+),\s+Page\s+(\d+)\]',  # [Doc 1, Page 5]
        r'\[Doc\s+(\d+),\s+Chunk\s+(\d+)\]',  # [Doc 1, Chunk 3]
        r'\[Document\s+(\d+)\]',              # [Document 1]
        r'\(Doc\s+(\d+)\)',                   # (Doc 1)
    ]

    def __init__(
        self,
        enable_citation_verification: bool = True,
        enable_quality_checks: bool = True
    ):
        """
        Initialize post-processing service.

        Args:
            enable_citation_verification: Verify citations against sources
            enable_quality_checks: Run quality checks on responses
        """
        self.enable_citation_verification = enable_citation_verification
        self.enable_quality_checks = enable_quality_checks
        self.logger = logging.getLogger(f"{__name__}.PostProcessingService")

    def process_response(
        self,
        llm_response: str,
        sources: List[Dict[str, Any]],
        query: str
    ) -> ProcessedResponse:
        """
        Process LLM response with citation extraction and verification.

        Args:
            llm_response: Raw LLM response text
            sources: List of source documents used in context
            query: Original user query

        Returns:
            ProcessedResponse with processed text and citations
        """
        self.logger.info("Processing RAG response")

        # Extract citations
        citations = self._extract_citations(llm_response)

        # Verify citations against sources
        if self.enable_citation_verification:
            citations = self._verify_citations(citations, sources)

        # Format response text
        processed_text = self._format_response(llm_response, citations)

        # Calculate quality score
        quality_score = 1.0
        if self.enable_quality_checks:
            quality_score = self._calculate_quality_score(
                llm_response, citations, sources, query
            )

        result = ProcessedResponse(
            original_text=llm_response,
            processed_text=processed_text,
            citations=citations,
            sources=sources,
            metadata={
                "total_citations": len(citations),
                "verified_citations": sum(1 for c in citations if c.verified),
                "unique_sources": len(set(c.document_id for c in citations))
            },
            quality_score=quality_score
        )

        self.logger.info(
            f"Processing complete: {len(citations)} citations, "
            f"quality={quality_score:.2f}"
        )

        return result

    def _extract_citations(self, text: str) -> List[Citation]:
        """
        Extract citations from text using regex patterns.

        Args:
            text: Text to extract citations from

        Returns:
            List of extracted citations
        """
        citations: List[Citation] = []
        seen_citations: Set[str] = set()

        for pattern in self.CITATION_PATTERNS:
            matches = re.finditer(pattern, text)

            for match in matches:
                citation_text = match.group(0)

                # Skip duplicates
                if citation_text in seen_citations:
                    continue

                seen_citations.add(citation_text)

                # Parse citation components
                groups = match.groups()

                if "Page" in citation_text:
                    # [Doc X, Page Y]
                    doc_id = int(groups[0])
                    page_num = int(groups[1])
                    citation = Citation(
                        document_id=doc_id,
                        page_number=page_num,
                        chunk_index=None,
                        citation_text=citation_text
                    )
                elif "Chunk" in citation_text:
                    # [Doc X, Chunk Y]
                    doc_id = int(groups[0])
                    chunk_idx = int(groups[1])
                    citation = Citation(
                        document_id=doc_id,
                        page_number=None,
                        chunk_index=chunk_idx,
                        citation_text=citation_text
                    )
                else:
                    # [Doc X] or (Doc X)
                    doc_id = int(groups[0])
                    citation = Citation(
                        document_id=doc_id,
                        page_number=None,
                        chunk_index=None,
                        citation_text=citation_text
                    )

                citations.append(citation)

        self.logger.debug(f"Extracted {len(citations)} citations")
        return citations

    def _verify_citations(
        self,
        citations: List[Citation],
        sources: List[Dict[str, Any]]
    ) -> List[Citation]:
        """
        Verify citations against source documents.

        Args:
            citations: List of citations to verify
            sources: List of source documents

        Returns:
            Updated citations with verification status
        """
        # Build source lookup
        source_docs: Set[int] = set()
        source_pages: Dict[int, Set[int]] = {}

        for source in sources:
            doc_id = source["document_id"]
            source_docs.add(doc_id)

            if "pages" in source:
                source_pages[doc_id] = set(source["pages"])

        # Verify each citation
        for citation in citations:
            # Check if document exists
            if citation.document_id not in source_docs:
                citation.verified = False
                continue

            # Check page number if specified
            if citation.page_number is not None:
                if citation.document_id in source_pages:
                    if citation.page_number in source_pages[citation.document_id]:
                        citation.verified = True
                    else:
                        citation.verified = False
                else:
                    # No page info available, assume verified
                    citation.verified = True
            else:
                # Document exists, no page to verify
                citation.verified = True

        verified_count = sum(1 for c in citations if c.verified)
        self.logger.debug(
            f"Verified {verified_count}/{len(citations)} citations"
        )

        return citations

    def _format_response(
        self,
        text: str,
        citations: List[Citation]
    ) -> str:
        """
        Format response text with enhanced citations.

        Args:
            text: Original response text
            citations: Extracted citations

        Returns:
            Formatted text
        """
        # For now, just clean up the text
        # In production, you might:
        # - Convert citations to clickable links
        # - Add citation numbers
        # - Format markdown

        formatted = text.strip()

        # Remove excessive whitespace
        formatted = re.sub(r'\n{3,}', '\n\n', formatted)

        # Ensure proper spacing around citations
        for citation in citations:
            # Add space before citation if needed
            pattern = rf'(\S)(\{re.escape(citation.citation_text)})'
            formatted = re.sub(pattern, r'\1 \2', formatted)

        return formatted

    def _calculate_quality_score(
        self,
        response: str,
        citations: List[Citation],
        sources: List[Dict[str, Any]],
        query: str
    ) -> float:
        """
        Calculate quality score for the response.

        Factors:
        - Citation presence and verification
        - Response length appropriateness
        - Query term presence
        - Source diversity

        Args:
            response: LLM response text
            citations: Extracted citations
            sources: Source documents
            query: Original query

        Returns:
            Quality score (0-1)
        """
        scores = []

        # Citation score
        if citations:
            verified_ratio = sum(1 for c in citations if c.verified) / len(citations)
            citation_score = verified_ratio
        else:
            # Penalize responses with no citations
            citation_score = 0.3

        scores.append(citation_score)

        # Length score (not too short, not too long)
        response_length = len(response.split())
        if 50 <= response_length <= 500:
            length_score = 1.0
        elif response_length < 50:
            length_score = 0.5
        else:
            length_score = 0.8

        scores.append(length_score)

        # Query relevance score (simple keyword matching)
        query_terms = set(query.lower().split())
        response_terms = set(response.lower().split())
        overlap = len(query_terms & response_terms)
        relevance_score = min(overlap / len(query_terms), 1.0) if query_terms else 0.5

        scores.append(relevance_score)

        # Source diversity score
        if citations:
            unique_docs = len(set(c.document_id for c in citations))
            diversity_score = min(unique_docs / 3, 1.0)  # Normalize to max 3 docs
        else:
            diversity_score = 0.5

        scores.append(diversity_score)

        # Calculate weighted average
        weights = [0.4, 0.2, 0.2, 0.2]  # Citation, length, relevance, diversity
        quality_score = sum(s * w for s, w in zip(scores, weights))

        self.logger.debug(
            f"Quality scores: citation={citation_score:.2f}, "
            f"length={length_score:.2f}, relevance={relevance_score:.2f}, "
            f"diversity={diversity_score:.2f}, overall={quality_score:.2f}"
        )

        return quality_score

    def detect_hallucination_indicators(
        self,
        response: str,
        context: str
    ) -> Dict[str, Any]:
        """
        Detect potential hallucination indicators (basic heuristics).

        Args:
            response: LLM response
            context: Original context provided

        Returns:
            Dictionary with hallucination indicators
        """
        indicators = {
            "high_confidence_unsupported": False,
            "specific_numbers_not_in_context": False,
            "invented_citations": False,
            "risk_level": "low"
        }

        # Check for high-confidence phrases without support
        confidence_phrases = [
            r"definitely", r"certainly", r"absolutely", r"without a doubt",
            r"it is clear that", r"obviously"
        ]

        for phrase in confidence_phrases:
            if re.search(phrase, response, re.IGNORECASE):
                indicators["high_confidence_unsupported"] = True
                break

        # Check for specific numbers not in context
        response_numbers = set(re.findall(r'\b\d+(?:\.\d+)?\b', response))
        context_numbers = set(re.findall(r'\b\d+(?:\.\d+)?\b', context))

        new_numbers = response_numbers - context_numbers
        if len(new_numbers) > 3:  # More than 3 new numbers
            indicators["specific_numbers_not_in_context"] = True

        # Determine risk level
        true_indicators = sum(1 for v in indicators.values() if v is True)
        if true_indicators >= 2:
            indicators["risk_level"] = "high"
        elif true_indicators == 1:
            indicators["risk_level"] = "medium"
        else:
            indicators["risk_level"] = "low"

        return indicators


def get_post_processing_service(
    enable_citation_verification: bool = True,
    enable_quality_checks: bool = True
) -> PostProcessingService:
    """
    Get post-processing service instance.

    Args:
        enable_citation_verification: Enable citation verification
        enable_quality_checks: Enable quality checks

    Returns:
        PostProcessingService instance
    """
    return PostProcessingService(
        enable_citation_verification=enable_citation_verification,
        enable_quality_checks=enable_quality_checks
    )
