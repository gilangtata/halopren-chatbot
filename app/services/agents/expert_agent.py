"""
Expert Agent for RAG Operations

The Expert Agent is responsible for knowledge-based responses using RAG.
It performs vector search, retrieves relevant context, and generates
accurate answers with source citations.

Responsibilities:
- Receive clarified queries from Frontliner Agent
- Perform vector similarity search
- Generate accurate, factual responses
- Provide source citations
- Return structured responses with metadata
"""

import logging
from typing import List, Dict, Any, Optional

from app.services.agents.base import Agent, AgentResponse, AgentAction
from app.services.llm.base import LLMService
from app.services.retrieval_service import VectorRetrievalService
from app.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)


class ExpertAgent(Agent):
    """
    Expert Agent for RAG-based knowledge retrieval and response generation.
    
    The Expert Agent focuses purely on providing accurate, knowledge-based
    answers using the RAG pipeline. It does not handle greetings, small talk,
    or ambiguity detection - those are handled by the Frontliner Agent.
    
    Example Usage:
        ```python
        expert = ExpertAgent(
            llm_service=llm_service,
            retrieval_service=retrieval_service,
            embedding_service=embedding_service
        )
        
        response = await expert.process_message(
            user_message="How do I reset my password?",
            conversation_history=[],
            project_id=1
        )
        
        print(response.message)
        print(f"Sources: {len(response.sources)}")
        ```
    """

    # System prompt for Expert Agent
    SYSTEM_PROMPT = """You are an expert knowledge assistant. Your role is to provide accurate, comprehensive answers based ONLY on the context provided from the knowledge base.

Guidelines:
1. ACCURACY: Base your answers strictly on the provided context
   - Never make up information
   - If the context doesn't contain the answer, clearly state this

2. CITATIONS: Reference sources when answering
   - Mention which document or section the information comes from
   - Be specific about sources (e.g., "According to the User Guide...")

3. COMPLETENESS: Provide thorough answers
   - Cover all relevant aspects found in the context
   - Include steps, examples, or details as needed
   - Use bullet points or numbered lists for clarity

4. CLARITY: Explain clearly and professionally
   - Break down complex information
   - Use technical terms appropriately
   - Maintain a professional, helpful tone

5. HONESTY: Acknowledge limitations
   - If information is partial, say so
   - If context is insufficient, explain what's missing
   - Don't speculate beyond the provided context

Format your response in a clear, structured manner."""

    def __init__(
        self,
        llm_service: LLMService,
        retrieval_service: VectorRetrievalService,
        embedding_service: Optional[EmbeddingService] = None,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        temperature: float = 0.3
    ):
        """
        Initialize Expert Agent.
        
        Args:
            llm_service: LLM service for response generation
            retrieval_service: Retrieval service for vector search
            embedding_service: Optional embedding service
            top_k: Number of chunks to retrieve (default: 5)
            similarity_threshold: Minimum similarity score (default: 0.7)
            temperature: LLM temperature for factual accuracy (default: 0.3)
        """
        super().__init__(name="expert", llm_service=llm_service)
        self.retrieval_service = retrieval_service
        self.embedding_service = embedding_service
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold
        self.temperature = temperature

    async def process_message(
        self,
        user_message: str,
        conversation_history: List[Dict[str, Any]],
        project_id: int,
        **kwargs
    ) -> AgentResponse:
        """
        Process query using RAG pipeline.
        
        Steps:
        1. Retrieve relevant context from vector database
        2. Build prompt with context and history
        3. Generate response using LLM
        4. Return structured response with sources
        
        Args:
            user_message: User's question (may be clarified by Frontliner)
            conversation_history: Recent conversation context
            project_id: Project ID for document retrieval
            **kwargs: Additional parameters (top_k, similarity_threshold, etc.)
        
        Returns:
            AgentResponse with answer and sources
        """
        self.logger.info(f"Expert Agent processing query: '{user_message[:100]}...'")
        
        try:
            # Extract optional parameters
            top_k = kwargs.get("top_k", self.top_k)
            similarity_threshold = kwargs.get("similarity_threshold", self.similarity_threshold)
            
            # Step 1: Retrieve relevant context
            self.logger.debug(f"Retrieving top {top_k} similar chunks")
            search_result = await self.retrieval_service.search(
                query=user_message,
                top_k=top_k,
                similarity_threshold=similarity_threshold
            )
            
            # Check if we found relevant context
            if not search_result.results:
                self.logger.warning("No relevant context found")
                return self._build_no_context_response(user_message)
            
            # Step 2: Prepare context and sources
            context_chunks = []
            sources = []
            
            for i, result in enumerate(search_result.results, 1):
                # Format context with source attribution
                doc_name = result.document_metadata.get("filename", "Unknown Document")
                context_chunks.append(
                    f"[Source {i}: {doc_name}]\n{result.chunk_text}"
                )
                
                # Prepare source metadata
                sources.append({
                    "chunk_id": result.chunk_id,
                    "document_id": result.document_id,
                    "document_name": doc_name,
                    "chunk_index": result.chunk_index,
                    "page_number": result.page_number,
                    "similarity_score": result.similarity_score,
                    "document_metadata": result.document_metadata
                })
            
            self.logger.debug(f"Retrieved {len(context_chunks)} context chunks")
            
            # Step 3: Build prompt
            prompt = self._build_rag_prompt(
                query=user_message,
                context=context_chunks,
                conversation_history=conversation_history
            )
            
            # Step 4: Generate response
            self.logger.debug("Generating response with LLM")
            generation_result = await self.llm_service.generate_response(
                prompt=prompt,
                temperature=self.temperature,
                max_tokens=1000
            )
            
            # Step 5: Build and return response
            response = AgentResponse(
                agent=self.name,
                action=AgentAction.RESPOND,
                message=generation_result.text,
                sources=sources,
                metadata={
                    "model": generation_result.model,
                    "provider": generation_result.provider,
                    "usage": generation_result.usage,
                    "num_sources": len(sources),
                    "avg_similarity": sum(s["similarity_score"] for s in sources) / len(sources),
                    "retrieval_time_ms": search_result.processing_time_ms
                },
                reasoning=f"Retrieved {len(sources)} relevant sources and generated knowledge-based response"
            )
            
            self._log_decision(
                action=AgentAction.RESPOND,
                reasoning=f"Generated response using {len(sources)} sources",
                metadata={"num_sources": len(sources)}
            )
            
            self.logger.info(f"Expert Agent completed: {len(generation_result.text)} chars, {len(sources)} sources")
            
            return response
            
        except Exception as e:
            self.logger.error(f"Expert Agent processing failed: {str(e)}", exc_info=True)
            return self._build_error_response(
                "I encountered an error while searching the knowledge base. Please try again.",
                exception=e
            )

    def _build_rag_prompt(
        self,
        query: str,
        context: List[str],
        conversation_history: List[Dict[str, Any]]
    ) -> str:
        """
        Build RAG prompt for Expert Agent.
        
        Args:
            query: User's question
            context: List of context chunks with source attribution
            conversation_history: Recent conversation turns
        
        Returns:
            Formatted prompt string
        """
        # Format context
        context_text = "\n\n".join(context)
        
        # Format conversation history (last 3 turns for context)
        history_text = ""
        if conversation_history:
            recent_history = conversation_history[-3:]
            history_lines = []
            for turn in recent_history:
                role = turn.get("role", "unknown").title()
                content = turn.get("content", "")
                history_lines.append(f"{role}: {content}")
            history_text = "\n".join(history_lines)
        
        # Build complete prompt
        prompt = f"""{self.SYSTEM_PROMPT}

Context from Knowledge Base:
{context_text}

Conversation History:
{history_text or "No previous conversation"}

User Question: {query}

Provide a comprehensive answer based on the context above. Include source references where appropriate."""
        
        return prompt

    def _build_no_context_response(self, query: str) -> AgentResponse:
        """
        Build response when no relevant context is found.
        
        Args:
            query: User's question
        
        Returns:
            AgentResponse indicating no context found
        """
        message = (
            "I don't have enough information in my knowledge base to answer that question accurately. "
            "The available documents don't contain relevant information about this topic. "
            "Could you please rephrase your question or ask about something else?"
        )
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.RESPOND,
            message=message,
            sources=[],
            metadata={"no_context": True},
            reasoning="No relevant context found in knowledge base"
        )

    async def process_query(
        self,
        query: str,
        conversation_history: List[Dict[str, Any]],
        project_id: int,
        **kwargs
    ) -> AgentResponse:
        """
        Alias for process_message for backward compatibility.
        
        This method provides the same functionality as process_message
        but with a more descriptive name for the Expert Agent's role.
        
        Args:
            query: User's question
            conversation_history: Recent conversation context
            project_id: Project ID for document retrieval
            **kwargs: Additional parameters
        
        Returns:
            AgentResponse with answer and sources
        """
        return await self.process_message(
            user_message=query,
            conversation_history=conversation_history,
            project_id=project_id,
            **kwargs
        )

    def set_retrieval_params(
        self,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None
    ):
        """
        Update retrieval parameters.
        
        Args:
            top_k: Number of chunks to retrieve
            similarity_threshold: Minimum similarity score
        """
        if top_k is not None:
            self.top_k = top_k
            self.logger.info(f"Updated top_k to {top_k}")
        
        if similarity_threshold is not None:
            self.similarity_threshold = similarity_threshold
            self.logger.info(f"Updated similarity_threshold to {similarity_threshold}")

    def set_temperature(self, temperature: float):
        """
        Update LLM temperature for response generation.
        
        Args:
            temperature: LLM temperature (0.0-1.0)
        """
        self.temperature = temperature
        self.logger.info(f"Updated temperature to {temperature}")

    def get_config(self) -> Dict[str, Any]:
        """
        Get current Expert Agent configuration.
        
        Returns:
            Dict with configuration parameters
        """
        return {
            "agent": self.name,
            "top_k": self.top_k,
            "similarity_threshold": self.similarity_threshold,
            "temperature": self.temperature,
            "llm_model": self.llm_service.get_model_name(),
            "llm_provider": self.llm_service.get_provider_name()
        }
