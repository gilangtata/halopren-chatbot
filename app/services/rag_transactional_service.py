"""
Transactional RAG Service

Provides transactional content generation with automatic saving to the database.
This service coordinates between the RAG generation and content repositories
to ensure atomic operations.

Features:
- Atomic transaction for generation and persistence
- Automatic database record creation
- Proper error handling with rollback
- Source chunk tracking and citation
- Uses NEW Content/Version schema with database triggers
"""

import logging
import time
from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.llm_service import get_llm_service, RAGResponse, SourceChunkModel
from app.services.retrieval_service import get_retrieval_service, VectorSearchResult, SearchResult
from app.repositories.content_repository import ContentRepository
from app.schemas.content import (
    ContentCreate,
    VersionCreate,
    SourceCreate,
    ContentType,
    ContentStatus,
    RagMode
)

logger = logging.getLogger(__name__)


class RAGTransactionalService:
    """
    Service for transactional RAG generation with database persistence.

    Orchestrates the generation and saving process within a single atomic
    database transaction, ensuring data consistency.

    Uses the NEW Content/Version schema with automatic database triggers.
    """

    def __init__(
        self,
        llm_service=None,
        retrieval_service_factory=None,
        content_repository_factory=None
    ):
        """
        Initialize the transactional RAG service.

        Args:
            llm_service: LLM service instance (creates default if not provided)
            retrieval_service_factory: Function to create retrieval service
            content_repository_factory: Function to create ContentRepository
        """
        self.llm_service = llm_service or get_llm_service()
        self.retrieval_service_factory = retrieval_service_factory or get_retrieval_service
        self.content_repository_factory = (
            content_repository_factory or
            (lambda db: ContentRepository(db))
        )

    async def generate_and_save_content_async(
        self,
        query: str,
        title: str,
        content_type: ContentType,
        top_k: int = 5,
        temperature: float = 0.7,
        max_tokens: Optional[int] = 2000,
        user_id: int = None,
        db: AsyncSession = None,
        system_instruction: Optional[str] = None,
        document_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Generate content using RAG and save to database in a single transaction.

        Uses the NEW Content/Version schema with automatic database triggers.

        Args:
            query: User's question/prompt for generation
            title: Title for the generated content
            content_type: Type of content to generate
            top_k: Number of document chunks to retrieve
            temperature: LLM temperature setting
            max_tokens: Maximum tokens for generation
            user_id: User ID for the content
            db: Database session for the transaction
            system_instruction: Optional system instruction for the LLM
            document_id: Optional document ID to search within (None for no RAG)

        Returns:
            Dictionary containing the created Content, Version, and metadata

        Raises:
            Exception: If any step fails, transaction will be rolled back
        """
        start_time = datetime.utcnow()
        retrieval_service = None
        rag_mode = RagMode.NONE
        rag_failure_reason = None
        context = ""
        source_chunks = []

        try:
            # Begin transaction logic - all operations use the same session
            retrieval_service = self.retrieval_service_factory(db)

            # Step 1: Try to retrieve relevant documents using RAG (if document_id provided)
            if document_id:
                logger.info(f"Retrieving documents for: '{query[:50]}...' (top_k={top_k})")
                try:
                    search_result = await retrieval_service.search(
                        query=query,
                        top_k=top_k,
                        similarity_threshold=0.3,
                        document_id=document_id
                    )

                    if not search_result.results:
                        logger.warning(f"No relevant documents found for query: '{query[:50]}...'")
                        rag_mode = RagMode.FAILED
                        rag_failure_reason = "No relevant documents found above similarity threshold"
                    else:
                        # Step 2: Build context from retrieved documents
                        context_parts = []
                        for result in search_result.results:
                            context_parts.append(f"Document {result.document_id}: {result.chunk_text}")
                            source_chunks.append(result)
                        context = "\n\n".join(context_parts)
                        rag_mode = RagMode.SUCCESS
                        logger.info(f"Found {len(source_chunks)} relevant document chunks")
                except Exception as e:
                    logger.warning(f"Document retrieval failed: {e}")
                    rag_mode = RagMode.FAILED
                    rag_failure_reason = f"Retrieval error: {str(e)[:200]}"

            # Step 3: Generate structured content using LLM
            logger.info(f"Generating content using LLM: '{title[:50]}...'")
            final_system_instruction = system_instruction or (
                f"You are an expert content creator for {content_type.value}. "
                f"Generate comprehensive, well-structured content based on the provided context."
            )

            rag_response = await self.llm_service.generate_structured_rag_response(
                query=query,
                context=context,
                source_chunks=source_chunks,
                system_instruction=final_system_instruction
            )

            # Calculate generation time
            generation_time_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)

            # Step 4: Create content + version using repository
            repo = self.content_repository_factory(db)

            # Prepare content data
            content_data = ContentCreate(
                title=title,
                type=content_type,
                status=ContentStatus.DRAFT,
                content=rag_response.generated_text,
                metadata={
                    "retrieval_method": rag_mode.value,
                    "context_length": len(context),
                    "sources_used": len(source_chunks),
                    "document_id": document_id
                },
                llm_model=rag_response.model,
                llm_provider=rag_response.provider,
                temperature=temperature
            )

            # Prepare version data with prompts
            version_data = VersionCreate(
                content=rag_response.generated_text,
                status=ContentStatus.DRAFT,
                user_prompt=query,
                system_prompt=final_system_instruction,
                final_prompt=f"{final_system_instruction}\n\nUser: {query}",
                change_notes="Initial version",
                rag_mode=rag_mode,
                rag_config={
                    "top_k": top_k,
                    "similarity_threshold": 0.3,
                    "document_id": document_id
                } if document_id else None,
                rag_failure_reason=rag_failure_reason,
                source_count=len(source_chunks),
                metadata={
                    "prompt": query,
                    "temperature": temperature,
                    "max_tokens": max_tokens
                },
                llm_model=rag_response.model,
                llm_provider=rag_response.provider,
                temperature=temperature,
                max_tokens=max_tokens,
                input_tokens=rag_response.usage.get("input_tokens", 0),
                output_tokens=rag_response.usage.get("output_tokens", 0),
                generation_time_ms=generation_time_ms
            )

            # Create content + version (version is auto-activated)
            content, version = await repo.create_content_with_version(
                content_data=content_data,
                version_data=version_data,
                user_id=user_id
            )

            # Step 5: Add RAG sources (only if RAG was successful)
            if rag_mode == RagMode.SUCCESS and rag_response.source_chunks:
                sources_to_add = [
                    SourceCreate(
                        chunk_id=chunk.chunk_id,
                        relevance_score=chunk.relevance_score,
                        rank_position=idx + 1,
                        usage_count=1,
                        metadata={
                            "document_id": chunk.document_id,
                            "retrieval_time": datetime.utcnow().isoformat()
                        }
                    )
                    for idx, chunk in enumerate(rag_response.source_chunks)
                ]

                await repo.add_sources_to_version(
                    version_id=version.id,
                    sources=sources_to_add
                )

            logger.info(f"Generated and saved content: {content.id} (version: {version.id}) in {generation_time_ms}ms")

            return {
                "content": content,
                "version": version,
                "source_count": len(rag_response.source_chunks),
                "generation_time_ms": generation_time_ms,
                "source_chunks": rag_response.source_chunks,
                "rag_mode": rag_mode.value
            }

        except Exception as e:
            logger.error(f"Transaction failed: {e}", exc_info=True)
            # The transaction will be rolled back automatically by FastAPI/SQLAlchemy
            raise


def get_rag_transactional_service(
    llm_service=None,
    retrieval_service_factory=None,
    content_repository_factory=None
) -> RAGTransactionalService:
    """
    Get RAG transactional service instance.

    Args:
        llm_service: LLM service instance
        retrieval_service_factory: Function to create retrieval service
        content_repository_factory: Function to create ContentRepository

    Returns:
        RAGTransactionalService instance
    """
    return RAGTransactionalService(
        llm_service=llm_service,
        retrieval_service_factory=retrieval_service_factory,
        content_repository_factory=content_repository_factory
    )