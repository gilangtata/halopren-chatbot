"""
RAG Generation Service

Orchestrates the complete RAG (Retrieval-Augmented Generation) pipeline:
1. Retrieve relevant context from vector database
2. Load conversation history
3. Build prompts with context and history
4. Generate responses using LLM
5. Save conversation turns

Features:
- Complete RAG pipeline orchestration
- Conversation context integration
- Source attribution
- Streaming support
- Error handling and fallbacks
"""

import logging
from typing import List, Dict, Any, Optional, AsyncIterator
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.retrieval_service import VectorRetrievalService, SearchResult
from app.services.conversation_service import ConversationService
from app.services.llm.base import LLMService, GenerationResult
from app.services.prompt_template import PromptTemplate, TemplatePreset, get_prompt_template

logger = logging.getLogger(__name__)


@dataclass
class RAGResponse:
    """
    Complete RAG response with generated text and metadata.
    
    Attributes:
        text: Generated response text
        sources: List of source documents/chunks used
        conversation_id: Optional conversation ID
        metadata: Additional metadata (model, tokens, processing time, etc.)
    """
    text: str
    sources: List[Dict[str, Any]]
    conversation_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "text": self.text,
            "sources": self.sources,
            "conversation_id": self.conversation_id,
            "metadata": self.metadata or {}
        }


class GenerationService:
    """
    Service for RAG-based response generation.
    
    Orchestrates retrieval, conversation management, prompt building,
    and LLM generation into a complete RAG pipeline.
    
    Example Usage:
        ```python
        generation_service = GenerationService(
            session=db_session,
            llm_service=llm_service,
            retrieval_service=retrieval_service,
            conversation_service=conversation_service
        )
        
        # Generate response
        response = await generation_service.generate_rag_response(
            query="How do I reset my password?",
            project_id=1,
            conversation_id="uuid-here"
        )
        
        print(response.text)
        print(f"Sources: {len(response.sources)}")
        ```
    """

    def __init__(
        self,
        session: AsyncSession,
        llm_service: LLMService,
        retrieval_service: Optional[VectorRetrievalService] = None,
        conversation_service: Optional[ConversationService] = None,
        prompt_template: Optional[PromptTemplate] = None
    ):
        """
        Initialize generation service.
        
        Args:
            session: Database session
            llm_service: LLM service for text generation
            retrieval_service: Retrieval service (creates default if not provided)
            conversation_service: Conversation service (creates default if not provided)
            prompt_template: Prompt template (uses default if not provided)
        """
        self.session = session
        self.llm_service = llm_service
        self.retrieval_service = retrieval_service or VectorRetrievalService(session)
        self.conversation_service = conversation_service or ConversationService(session)
        self.prompt_template = prompt_template or get_prompt_template()
        self.logger = logging.getLogger(__name__)

    async def generate_rag_response(
        self,
        query: str,
        project_id: int,
        conversation_id: Optional[UUID] = None,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        save_conversation: bool = True
    ) -> RAGResponse:
        """
        Generate RAG response for a query.
        
        Complete pipeline:
        1. Retrieve relevant context from vector database
        2. Load conversation history (if conversation_id provided)
        3. Build prompt with context and history
        4. Generate response using LLM
        5. Save conversation turn (if save_conversation=True)
        
        Args:
            query: User's question
            project_id: Project ID for document filtering
            conversation_id: Optional conversation ID for history
            top_k: Number of chunks to retrieve
            similarity_threshold: Minimum similarity score
            temperature: LLM temperature (0.0-1.0)
            max_tokens: Maximum tokens to generate
            save_conversation: Whether to save conversation turn
        
        Returns:
            RAGResponse with generated text and sources
        
        Example:
            >>> response = await service.generate_rag_response(
            ...     query="What is RAG?",
            ...     project_id=1,
            ...     top_k=3
            ... )
            >>> print(response.text)
            >>> print(f"Used {len(response.sources)} sources")
        """
        self.logger.info(f"Starting RAG generation for query: '{query[:100]}...'")
        
        try:
            # Step 1: Retrieve relevant context
            self.logger.debug(f"Retrieving top {top_k} similar chunks")
            search_result = await self.retrieval_service.search(
                query=query,
                top_k=top_k,
                similarity_threshold=similarity_threshold
            )
            
            if not search_result.results:
                self.logger.warning("No relevant context found for query")
                return await self._generate_no_context_response(
                    query=query,
                    conversation_id=conversation_id,
                    save_conversation=save_conversation
                )
            
            # Extract context chunks and prepare sources
            context_chunks = [result.chunk_text for result in search_result.results]
            sources = self._prepare_sources(search_result.results)
            
            self.logger.debug(f"Retrieved {len(context_chunks)} context chunks")
            
            # Step 2: Load conversation history
            conversation_history = []
            if conversation_id:
                self.logger.debug(f"Loading conversation history for {conversation_id}")
                conversation_history = await self.conversation_service.get_history(
                    conversation_id=conversation_id,
                    limit=10
                )
            
            # Step 3: Build prompt
            self.logger.debug("Building prompt with context and history")
            prompt = self.prompt_template.build_prompt(
                query=query,
                context=context_chunks,
                conversation_history=conversation_history
            )
            
            # Step 4: Generate response
            self.logger.debug("Generating response with LLM")
            generation_result = await self.llm_service.generate_response(
                prompt=prompt,
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            # Step 5: Save conversation turn
            if save_conversation and conversation_id:
                self.logger.debug("Saving conversation turn")
                await self.conversation_service.add_turn(
                    conversation_id=conversation_id,
                    user_message=query,
                    assistant_message=generation_result.text,
                    context_used=sources,
                    metadata={
                        "model": generation_result.model,
                        "provider": generation_result.provider,
                        "usage": generation_result.usage,
                        "num_sources": len(sources),
                        "retrieval_time_ms": search_result.processing_time_ms
                    }
                )
            
            # Build response
            response = RAGResponse(
                text=generation_result.text,
                sources=sources,
                conversation_id=str(conversation_id) if conversation_id else None,
                metadata={
                    "model": generation_result.model,
                    "provider": generation_result.provider,
                    "usage": generation_result.usage,
                    "num_sources": len(sources),
                    "retrieval_time_ms": search_result.processing_time_ms,
                    "generation_metadata": generation_result.metadata
                }
            )
            
            self.logger.info(
                f"RAG generation completed: {len(generation_result.text)} chars, "
                f"{len(sources)} sources"
            )
            
            return response
            
        except Exception as e:
            self.logger.error(f"RAG generation failed: {str(e)}", exc_info=True)
            
            # Return error response
            error_response = RAGResponse(
                text="I apologize, but I encountered an error while processing your request. Please try again.",
                sources=[],
                conversation_id=str(conversation_id) if conversation_id else None,
                metadata={"error": str(e)}
            )
            
            return error_response

    async def _generate_no_context_response(
        self,
        query: str,
        conversation_id: Optional[UUID] = None,
        save_conversation: bool = True
    ) -> RAGResponse:
        """
        Generate response when no relevant context is found.
        
        Args:
            query: User's question
            conversation_id: Optional conversation ID
            save_conversation: Whether to save conversation turn
        
        Returns:
            RAGResponse with no-context message
        """
        no_context_message = (
            "I don't have enough information in my knowledge base to answer that question accurately. "
            "Could you please rephrase your question or provide more details?"
        )
        
        # Save conversation turn if requested
        if save_conversation and conversation_id:
            await self.conversation_service.add_turn(
                conversation_id=conversation_id,
                user_message=query,
                assistant_message=no_context_message,
                context_used=[],
                metadata={"no_context": True}
            )
        
        return RAGResponse(
            text=no_context_message,
            sources=[],
            conversation_id=str(conversation_id) if conversation_id else None,
            metadata={"no_context": True}
        )

    def _prepare_sources(self, search_results: List[SearchResult]) -> List[Dict[str, Any]]:
        """
        Prepare source attribution from search results.
        
        Args:
            search_results: List of search results
        
        Returns:
            List of source dictionaries
        """
        sources = []
        for result in search_results:
            source = {
                "chunk_id": result.chunk_id,
                "document_id": result.document_id,
                "chunk_index": result.chunk_index,
                "similarity_score": result.similarity_score,
                "document_metadata": result.document_metadata
            }
            
            # Add document name if available
            if result.document_metadata:
                source["document_name"] = result.document_metadata.get("filename", "Unknown")
            
            # Add page number if available
            if result.page_number:
                source["page_number"] = result.page_number
            
            sources.append(source)
        
        return sources

    async def stream_rag_response(
        self,
        query: str,
        project_id: int,
        conversation_id: Optional[UUID] = None,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        save_conversation: bool = True
    ) -> AsyncIterator[str]:
        """
        Stream RAG response token by token.
        
        This method performs the same RAG pipeline but streams the LLM
        response as it's generated, providing real-time feedback.
        
        Args:
            query: User's question
            project_id: Project ID for document filtering
            conversation_id: Optional conversation ID for history
            top_k: Number of chunks to retrieve
            similarity_threshold: Minimum similarity score
            temperature: LLM temperature (0.0-1.0)
            max_tokens: Maximum tokens to generate
            save_conversation: Whether to save conversation turn
        
        Yields:
            str: Response tokens as they are generated
        
        Example:
            >>> async for token in service.stream_rag_response(
            ...     query="Explain RAG",
            ...     project_id=1
            ... ):
            ...     print(token, end="", flush=True)
        """
        self.logger.info(f"Starting streaming RAG generation for query: '{query[:100]}...'")
        
        try:
            # Step 1: Retrieve relevant context
            search_result = await self.retrieval_service.search(
                query=query,
                top_k=top_k,
                similarity_threshold=similarity_threshold
            )
            
            if not search_result.results:
                # Yield no-context message
                no_context_message = (
                    "I don't have enough information in my knowledge base to answer that question accurately."
                )
                yield no_context_message
                return
            
            # Extract context chunks
            context_chunks = [result.chunk_text for result in search_result.results]
            sources = self._prepare_sources(search_result.results)
            
            # Step 2: Load conversation history
            conversation_history = []
            if conversation_id:
                conversation_history = await self.conversation_service.get_history(
                    conversation_id=conversation_id,
                    limit=10
                )
            
            # Step 3: Build prompt
            prompt = self.prompt_template.build_prompt(
                query=query,
                context=context_chunks,
                conversation_history=conversation_history
            )
            
            # Step 4: Stream response
            full_response = ""
            async for token in self.llm_service.stream_response(
                prompt=prompt,
                temperature=temperature,
                max_tokens=max_tokens
            ):
                full_response += token
                yield token
            
            # Step 5: Save conversation turn after streaming completes
            if save_conversation and conversation_id:
                await self.conversation_service.add_turn(
                    conversation_id=conversation_id,
                    user_message=query,
                    assistant_message=full_response,
                    context_used=sources,
                    metadata={
                        "streaming": True,
                        "num_sources": len(sources)
                    }
                )
            
            self.logger.info("Streaming RAG generation completed")
            
        except Exception as e:
            self.logger.error(f"Streaming RAG generation failed: {str(e)}", exc_info=True)
            yield "I apologize, but I encountered an error while processing your request."

    async def generate_with_custom_template(
        self,
        query: str,
        project_id: int,
        template_preset: TemplatePreset,
        conversation_id: Optional[UUID] = None,
        **kwargs
    ) -> RAGResponse:
        """
        Generate RAG response using a specific template preset.
        
        Args:
            query: User's question
            project_id: Project ID
            template_preset: Template preset to use
            conversation_id: Optional conversation ID
            **kwargs: Additional arguments for generate_rag_response
        
        Returns:
            RAGResponse with generated text and sources
        
        Example:
            >>> response = await service.generate_with_custom_template(
            ...     query="Explain the API",
            ...     project_id=1,
            ...     template_preset=TemplatePreset.TECHNICAL
            ... )
        """
        # Create custom template
        custom_template = get_prompt_template(preset=template_preset)
        
        # Temporarily swap template
        original_template = self.prompt_template
        self.prompt_template = custom_template
        
        try:
            response = await self.generate_rag_response(
                query=query,
                project_id=project_id,
                conversation_id=conversation_id,
                **kwargs
            )
            return response
        finally:
            # Restore original template
            self.prompt_template = original_template

    def set_prompt_template(
        self,
        template: Optional[PromptTemplate] = None,
        preset: Optional[TemplatePreset] = None,
        custom_template: Optional[str] = None
    ):
        """
        Set the prompt template for this service.
        
        Args:
            template: PromptTemplate instance
            preset: Template preset
            custom_template: Custom template string
        
        Example:
            >>> service.set_prompt_template(preset=TemplatePreset.CONVERSATIONAL)
            >>> # or
            >>> service.set_prompt_template(custom_template="Answer {query} using {context}")
        """
        if template:
            self.prompt_template = template
        else:
            self.prompt_template = get_prompt_template(
                preset=preset,
                custom_template=custom_template
            )
        
        self.logger.info(f"Prompt template updated")

    def get_service_info(self) -> Dict[str, Any]:
        """
        Get information about the generation service configuration.
        
        Returns:
            Dict with service metadata
        """
        return {
            "llm_provider": self.llm_service.get_provider_name(),
            "llm_model": self.llm_service.get_model_name(),
            "prompt_template_info": self.prompt_template.get_template_info(),
            "retrieval_service": "VectorRetrievalService",
            "conversation_service": "ConversationService"
        }


# Factory function for dependency injection
def get_generation_service(
    session: AsyncSession,
    llm_service: LLMService,
    retrieval_service: Optional[VectorRetrievalService] = None,
    conversation_service: Optional[ConversationService] = None,
    prompt_template: Optional[PromptTemplate] = None
) -> GenerationService:
    """
    Create a generation service instance.
    
    Args:
        session: Database session
        llm_service: LLM service
        retrieval_service: Optional retrieval service
        conversation_service: Optional conversation service
        prompt_template: Optional prompt template
    
    Returns:
        GenerationService instance
    """
    return GenerationService(
        session=session,
        llm_service=llm_service,
        retrieval_service=retrieval_service,
        conversation_service=conversation_service,
        prompt_template=prompt_template
    )
