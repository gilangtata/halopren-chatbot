"""
Agent Orchestrator for Multi-Agent System

The Agent Orchestrator coordinates the multi-agent system, managing
agent initialization, message routing, and mode switching between
direct RAG mode and multi-agent mode.

Features:
- Agent initialization and coordination
- Mode switching (direct vs multi-agent)
- Conversation service integration
- Agent decision logging
- Flexible configuration
"""

import logging
from typing import Optional, Dict, Any, List
from uuid import UUID
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.agents.base import Agent, AgentResponse, AgentAction
from app.services.agents.expert_agent import ExpertAgent
from app.services.agents.frontliner_agent import FrontlinerAgent
from app.services.llm.base import LLMService
from app.services.retrieval_service import VectorRetrievalService
from app.services.conversation_service import ConversationService
from app.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)


class AgentMode(str, Enum):
    """
    Agent system operational modes.
    
    - DIRECT: Single Expert Agent handles all queries (simple, fast)
    - MULTI_AGENT: Frontliner + Expert two-tier system (intelligent, better UX)
    """
    DIRECT = "direct"
    MULTI_AGENT = "multi_agent"


class AgentOrchestrator:
    """
    Orchestrator for the multi-agent system.
    
    Manages agent lifecycle, coordinates message routing, and handles
    mode switching between direct RAG and multi-agent modes.
    
    Example Usage:
        ```python
        # Initialize orchestrator
        orchestrator = AgentOrchestrator(
            session=db_session,
            llm_service=llm_service,
            retrieval_service=retrieval_service,
            conversation_service=conversation_service,
            enable_multi_agent=True
        )
        
        # Process message
        response = await orchestrator.process_message(
            user_message="How do I reset my password?",
            project_id=1,
            conversation_id=conversation_id
        )
        
        print(response.message)
        print(f"Agent: {response.agent}")
        print(f"Sources: {len(response.sources or [])}")
        ```
    """

    def __init__(
        self,
        session: AsyncSession,
        llm_service: LLMService,
        retrieval_service: VectorRetrievalService,
        conversation_service: Optional[ConversationService] = None,
        embedding_service: Optional[EmbeddingService] = None,
        enable_multi_agent: bool = True,
        expert_config: Optional[Dict[str, Any]] = None,
        frontliner_config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize Agent Orchestrator.
        
        Args:
            session: Database session
            llm_service: LLM service for agents
            retrieval_service: Retrieval service for Expert Agent
            conversation_service: Conversation service (creates default if not provided)
            embedding_service: Optional embedding service
            enable_multi_agent: Whether to enable multi-agent mode (default: True)
            expert_config: Optional Expert Agent configuration
            frontliner_config: Optional Frontliner Agent configuration
        """
        self.session = session
        self.llm_service = llm_service
        self.retrieval_service = retrieval_service
        self.conversation_service = conversation_service or ConversationService(session)
        self.embedding_service = embedding_service
        self.enable_multi_agent = enable_multi_agent
        self.logger = logging.getLogger(__name__)
        
        # Initialize agents based on mode
        self._initialize_agents(expert_config, frontliner_config)
        
        # Log initialization
        mode = AgentMode.MULTI_AGENT if enable_multi_agent else AgentMode.DIRECT
        self.logger.info(f"Agent Orchestrator initialized in {mode.value} mode")

    def _initialize_agents(
        self,
        expert_config: Optional[Dict[str, Any]] = None,
        frontliner_config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize agents based on configuration.
        
        Args:
            expert_config: Expert Agent configuration
            frontliner_config: Frontliner Agent configuration
        """
        # Initialize Expert Agent (always needed)
        expert_config = expert_config or {}
        self.expert_agent = ExpertAgent(
            llm_service=self.llm_service,
            retrieval_service=self.retrieval_service,
            embedding_service=self.embedding_service,
            top_k=expert_config.get("top_k", 5),
            similarity_threshold=expert_config.get("similarity_threshold", 0.7),
            temperature=expert_config.get("temperature", 0.3)
        )
        
        # Initialize Frontliner Agent (only if multi-agent mode)
        if self.enable_multi_agent:
            frontliner_config = frontliner_config or {}
            self.frontliner_agent = FrontlinerAgent(
                llm_service=self.llm_service,
                expert_agent=self.expert_agent,
                temperature=frontliner_config.get("temperature", 0.3),
                max_clarification_attempts=frontliner_config.get("max_clarification_attempts", 2)
            )
        else:
            self.frontliner_agent = None

    async def process_message(
        self,
        user_message: str,
        project_id: int,
        conversation_id: Optional[UUID] = None,
        platform: str = "api",
        platform_user_id: Optional[str] = None,
        save_conversation: bool = True,
        **kwargs
    ) -> AgentResponse:
        """
        Process user message through the agent system.
        
        Routes the message through the appropriate agent(s) based on
        the current mode (direct or multi-agent).
        
        Args:
            user_message: User's message
            project_id: Project ID for context
            conversation_id: Optional conversation ID for history
            platform: Platform name (api, telegram, whatsapp, web)
            platform_user_id: Optional platform user ID
            save_conversation: Whether to save conversation turn (default: True)
            **kwargs: Additional parameters for agents
        
        Returns:
            AgentResponse with final message and metadata
        
        Example:
            >>> response = await orchestrator.process_message(
            ...     user_message="What is RAG?",
            ...     project_id=1,
            ...     conversation_id=conversation_id
            ... )
            >>> print(response.message)
        """
        self.logger.info(
            f"Processing message in {self.get_mode().value} mode: '{user_message[:100]}...'"
        )
        
        try:
            # Get or create conversation if needed
            if save_conversation and not conversation_id and platform_user_id:
                conversation = await self.conversation_service.get_or_create_conversation(
                    project_id=project_id,
                    platform=platform,
                    platform_user_id=platform_user_id
                )
                conversation_id = conversation.id
            
            # Load conversation history
            conversation_history = []
            if conversation_id:
                conversation_history = await self.conversation_service.get_history(
                    conversation_id=conversation_id,
                    limit=10
                )
            
            # Route through appropriate agent system
            if self.enable_multi_agent and self.frontliner_agent:
                # Multi-agent mode: Frontliner orchestrates
                self.logger.debug("Routing through Frontliner Agent")
                response = await self.frontliner_agent.process_message(
                    user_message=user_message,
                    conversation_history=conversation_history,
                    project_id=project_id,
                    **kwargs
                )
            else:
                # Direct mode: Expert handles directly
                self.logger.debug("Routing directly to Expert Agent")
                response = await self.expert_agent.process_query(
                    query=user_message,
                    conversation_history=conversation_history,
                    project_id=project_id,
                    **kwargs
                )
            
            # Save conversation turn if requested
            if save_conversation and conversation_id:
                await self._save_conversation_turn(
                    conversation_id=conversation_id,
                    user_message=user_message,
                    response=response
                )
            
            # Add orchestrator metadata
            response.add_metadata("orchestrator_mode", self.get_mode().value)
            response.add_metadata("conversation_id", str(conversation_id) if conversation_id else None)
            
            self.logger.info(
                f"Message processed successfully: agent={response.agent}, "
                f"action={response.action.value}, sources={len(response.sources or [])}"
            )
            
            return response
            
        except Exception as e:
            self.logger.error(f"Message processing failed: {str(e)}", exc_info=True)
            
            # Return error response
            return AgentResponse(
                agent="orchestrator",
                action=AgentAction.ERROR,
                message="I apologize, but I encountered an error while processing your request. Please try again.",
                metadata={"error": str(e), "error_type": type(e).__name__}
            )

    async def _save_conversation_turn(
        self,
        conversation_id: UUID,
        user_message: str,
        response: AgentResponse
    ):
        """
        Save conversation turn to database.
        
        Args:
            conversation_id: Conversation ID
            user_message: User's message
            response: Agent response
        """
        try:
            await self.conversation_service.add_turn(
                conversation_id=conversation_id,
                user_message=user_message,
                assistant_message=response.message,
                context_used=response.sources,
                metadata={
                    "agent": response.agent,
                    "action": response.action.value,
                    "reasoning": response.reasoning,
                    "agent_metadata": response.metadata
                }
            )
            self.logger.debug(f"Conversation turn saved for {conversation_id}")
        except Exception as e:
            self.logger.error(f"Failed to save conversation turn: {str(e)}", exc_info=True)
            # Don't fail the request if conversation saving fails

    def switch_mode(self, enable_multi_agent: bool):
        """
        Switch between direct and multi-agent modes.
        
        Args:
            enable_multi_agent: True for multi-agent mode, False for direct mode
        
        Example:
            >>> # Switch to direct mode
            >>> orchestrator.switch_mode(enable_multi_agent=False)
            >>> 
            >>> # Switch to multi-agent mode
            >>> orchestrator.switch_mode(enable_multi_agent=True)
        """
        if enable_multi_agent == self.enable_multi_agent:
            self.logger.info(f"Already in {self.get_mode().value} mode")
            return
        
        self.enable_multi_agent = enable_multi_agent
        
        # Re-initialize agents if switching to multi-agent mode
        if enable_multi_agent and not self.frontliner_agent:
            self.frontliner_agent = FrontlinerAgent(
                llm_service=self.llm_service,
                expert_agent=self.expert_agent
            )
        
        self.logger.info(f"Switched to {self.get_mode().value} mode")

    def get_mode(self) -> AgentMode:
        """
        Get current operational mode.
        
        Returns:
            AgentMode enum value
        """
        return AgentMode.MULTI_AGENT if self.enable_multi_agent else AgentMode.DIRECT

    def get_expert_agent(self) -> ExpertAgent:
        """
        Get the Expert Agent instance.
        
        Returns:
            ExpertAgent instance
        """
        return self.expert_agent

    def get_frontliner_agent(self) -> Optional[FrontlinerAgent]:
        """
        Get the Frontliner Agent instance.
        
        Returns:
            FrontlinerAgent instance or None if in direct mode
        """
        return self.frontliner_agent

    def update_expert_config(self, **config):
        """
        Update Expert Agent configuration.
        
        Args:
            **config: Configuration parameters (top_k, similarity_threshold, temperature)
        
        Example:
            >>> orchestrator.update_expert_config(
            ...     top_k=10,
            ...     similarity_threshold=0.8
            ... )
        """
        if "top_k" in config:
            self.expert_agent.set_retrieval_params(top_k=config["top_k"])
        
        if "similarity_threshold" in config:
            self.expert_agent.set_retrieval_params(similarity_threshold=config["similarity_threshold"])
        
        if "temperature" in config:
            self.expert_agent.set_temperature(config["temperature"])
        
        self.logger.info(f"Expert Agent configuration updated: {config}")

    def update_frontliner_config(self, **config):
        """
        Update Frontliner Agent configuration.
        
        Args:
            **config: Configuration parameters (temperature, max_clarification_attempts)
        
        Example:
            >>> orchestrator.update_frontliner_config(
            ...     temperature=0.5,
            ...     max_clarification_attempts=3
            ... )
        """
        if not self.frontliner_agent:
            self.logger.warning("Cannot update Frontliner config: not in multi-agent mode")
            return
        
        if "temperature" in config:
            self.frontliner_agent.set_temperature(config["temperature"])
        
        if "max_clarification_attempts" in config:
            self.frontliner_agent.max_clarification_attempts = config["max_clarification_attempts"]
        
        self.logger.info(f"Frontliner Agent configuration updated: {config}")

    def get_config(self) -> Dict[str, Any]:
        """
        Get current orchestrator configuration.
        
        Returns:
            Dict with configuration details
        """
        config = {
            "mode": self.get_mode().value,
            "enable_multi_agent": self.enable_multi_agent,
            "expert_agent": self.expert_agent.get_config(),
            "llm_provider": self.llm_service.get_provider_name(),
            "llm_model": self.llm_service.get_model_name()
        }
        
        if self.frontliner_agent:
            config["frontliner_agent"] = self.frontliner_agent.get_config()
        
        return config

    def get_stats(self) -> Dict[str, Any]:
        """
        Get orchestrator statistics.
        
        Returns:
            Dict with statistics
        """
        return {
            "mode": self.get_mode().value,
            "has_expert_agent": self.expert_agent is not None,
            "has_frontliner_agent": self.frontliner_agent is not None,
            "config": self.get_config()
        }

    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on agent system.
        
        Returns:
            Dict with health status
        """
        health = {
            "orchestrator": "healthy",
            "mode": self.get_mode().value,
            "agents": {}
        }
        
        # Check LLM service
        try:
            llm_healthy = await self.llm_service.check_health()
            health["llm_service"] = "healthy" if llm_healthy else "unhealthy"
        except Exception as e:
            health["llm_service"] = f"error: {str(e)}"
        
        # Check Expert Agent
        health["agents"]["expert"] = "initialized" if self.expert_agent else "not_initialized"
        
        # Check Frontliner Agent
        if self.enable_multi_agent:
            health["agents"]["frontliner"] = "initialized" if self.frontliner_agent else "not_initialized"
        else:
            health["agents"]["frontliner"] = "disabled"
        
        return health


# Factory function for dependency injection
def get_agent_orchestrator(
    session: AsyncSession,
    llm_service: LLMService,
    retrieval_service: VectorRetrievalService,
    conversation_service: Optional[ConversationService] = None,
    embedding_service: Optional[EmbeddingService] = None,
    enable_multi_agent: bool = True,
    expert_config: Optional[Dict[str, Any]] = None,
    frontliner_config: Optional[Dict[str, Any]] = None
) -> AgentOrchestrator:
    """
    Create an Agent Orchestrator instance.
    
    Args:
        session: Database session
        llm_service: LLM service
        retrieval_service: Retrieval service
        conversation_service: Optional conversation service
        embedding_service: Optional embedding service
        enable_multi_agent: Whether to enable multi-agent mode
        expert_config: Optional Expert Agent configuration
        frontliner_config: Optional Frontliner Agent configuration
    
    Returns:
        AgentOrchestrator instance
    """
    return AgentOrchestrator(
        session=session,
        llm_service=llm_service,
        retrieval_service=retrieval_service,
        conversation_service=conversation_service,
        embedding_service=embedding_service,
        enable_multi_agent=enable_multi_agent,
        expert_config=expert_config,
        frontliner_config=frontliner_config
    )
