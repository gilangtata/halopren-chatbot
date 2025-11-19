"""
Agent Base Classes and Interfaces

Defines the abstract agent interface and common data structures
for the multi-agent system.

Features:
- Abstract Agent interface
- AgentResponse dataclass for structured responses
- AgentAction enum for action types
- Agent communication protocol
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum

logger = logging.getLogger(__name__)


class AgentAction(str, Enum):
    """
    Actions that an agent can take.
    
    - RESPOND: Directly respond to the user
    - CLARIFY: Request clarification from the user
    - CALL_EXPERT: Route to Expert Agent for knowledge-based response
    - ERROR: Error occurred during processing
    """
    RESPOND = "respond"
    CLARIFY = "clarify"
    CALL_EXPERT = "call_expert"
    ERROR = "error"


@dataclass
class AgentResponse:
    """
    Structured response from an agent.
    
    This dataclass encapsulates all information about an agent's decision
    and response, enabling clear communication between agents and the orchestrator.
    
    Attributes:
        agent: Name of the agent that generated this response
        action: Action the agent decided to take
        message: The message to send to the user
        sources: Optional list of source documents/chunks (for Expert Agent)
        metadata: Additional metadata about the decision/response
        reasoning: Optional explanation of why the agent chose this action
    
    Example:
        >>> response = AgentResponse(
        ...     agent="frontliner",
        ...     action=AgentAction.RESPOND,
        ...     message="Hello! How can I help you today?",
        ...     reasoning="Simple greeting detected"
        ... )
    """
    agent: str
    action: AgentAction
    message: str
    sources: Optional[List[Dict[str, Any]]] = None
    metadata: Optional[Dict[str, Any]] = field(default_factory=dict)
    reasoning: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert to dictionary representation.
        
        Returns:
            Dict with all response fields
        """
        return {
            "agent": self.agent,
            "action": self.action.value,
            "message": self.message,
            "sources": self.sources or [],
            "metadata": self.metadata or {},
            "reasoning": self.reasoning
        }

    def add_metadata(self, key: str, value: Any):
        """
        Add metadata to the response.
        
        Args:
            key: Metadata key
            value: Metadata value
        """
        if self.metadata is None:
            self.metadata = {}
        self.metadata[key] = value

    def has_sources(self) -> bool:
        """Check if response has sources."""
        return self.sources is not None and len(self.sources) > 0


class Agent(ABC):
    """
    Abstract base class for all agents in the multi-agent system.
    
    All agents (Frontliner, Expert, or custom agents) must implement
    this interface to ensure consistent behavior and communication.
    
    The agent interface defines:
    - How agents process messages
    - How agents communicate their decisions
    - How agents handle errors
    
    Example Implementation:
        ```python
        class CustomAgent(Agent):
            def __init__(self, llm_service: LLMService):
                super().__init__(name="custom", llm_service=llm_service)
            
            async def process_message(
                self,
                user_message: str,
                conversation_history: List[Dict],
                project_id: int,
                **kwargs
            ) -> AgentResponse:
                # Custom processing logic
                return AgentResponse(
                    agent=self.name,
                    action=AgentAction.RESPOND,
                    message="Custom response"
                )
        ```
    """

    def __init__(self, name: str, llm_service: Any):
        """
        Initialize agent.
        
        Args:
            name: Agent name (e.g., "frontliner", "expert")
            llm_service: LLM service for text generation
        """
        self.name = name
        self.llm_service = llm_service
        self.logger = logging.getLogger(f"{__name__}.{name}")

    @abstractmethod
    async def process_message(
        self,
        user_message: str,
        conversation_history: List[Dict[str, Any]],
        project_id: int,
        **kwargs
    ) -> AgentResponse:
        """
        Process a user message and return an agent response.
        
        This is the main entry point for agent processing. The agent
        analyzes the message, makes decisions, and returns a structured
        response indicating what action to take.
        
        Args:
            user_message: The user's message text
            conversation_history: Recent conversation history
            project_id: Project ID for context
            **kwargs: Additional agent-specific parameters
        
        Returns:
            AgentResponse with action and message
        
        Raises:
            Exception: If processing fails
        
        Example:
            >>> response = await agent.process_message(
            ...     user_message="Hello!",
            ...     conversation_history=[],
            ...     project_id=1
            ... )
            >>> print(response.action)  # AgentAction.RESPOND
            >>> print(response.message)  # "Hello! How can I help?"
        """
        pass

    def get_name(self) -> str:
        """
        Get the agent's name.
        
        Returns:
            Agent name
        """
        return self.name

    def _build_error_response(
        self,
        error_message: str,
        exception: Optional[Exception] = None
    ) -> AgentResponse:
        """
        Build an error response.
        
        Args:
            error_message: User-friendly error message
            exception: Optional exception that caused the error
        
        Returns:
            AgentResponse with error action
        """
        self.logger.error(f"Agent error: {error_message}", exc_info=exception)
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.ERROR,
            message=error_message,
            metadata={
                "error": str(exception) if exception else error_message,
                "error_type": type(exception).__name__ if exception else "AgentError"
            }
        )

    def _log_decision(
        self,
        action: AgentAction,
        reasoning: str,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Log agent decision for debugging and monitoring.
        
        Args:
            action: Action taken
            reasoning: Reasoning for the action
            metadata: Optional additional metadata
        """
        self.logger.info(
            f"Agent '{self.name}' decision: {action.value} - {reasoning}",
            extra={"metadata": metadata or {}}
        )


@dataclass
class AgentConfig:
    """
    Configuration for agent behavior.
    
    Attributes:
        temperature: LLM temperature for agent decisions
        max_tokens: Maximum tokens for agent responses
        enable_logging: Whether to log agent decisions
        timeout_seconds: Timeout for agent processing
    """
    temperature: float = 0.3
    max_tokens: int = 500
    enable_logging: bool = True
    timeout_seconds: int = 30


class AgentCommunicationProtocol:
    """
    Protocol for agent-to-agent communication.
    
    Defines how agents communicate with each other in the multi-agent system.
    This is used when one agent needs to call another agent (e.g., Frontliner
    calling Expert).
    """

    @staticmethod
    def create_expert_query(
        original_query: str,
        clarified_context: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        Create a query package for the Expert Agent.
        
        Args:
            original_query: Original user query
            clarified_context: Optional clarified context from Frontliner
            conversation_history: Optional conversation history
        
        Returns:
            Dict with query package for Expert
        """
        return {
            "query": clarified_context or original_query,
            "original_query": original_query,
            "conversation_history": conversation_history or [],
            "from_agent": "frontliner"
        }

    @staticmethod
    def format_expert_response(
        expert_response: AgentResponse,
        add_friendly_tone: bool = True
    ) -> str:
        """
        Format Expert Agent response for user presentation.
        
        Args:
            expert_response: Response from Expert Agent
            add_friendly_tone: Whether to add friendly formatting
        
        Returns:
            Formatted message string
        """
        message = expert_response.message
        
        if add_friendly_tone and not message.startswith(("Hello", "Hi", "Sure")):
            # Add a friendly opening if not already present
            message = f"Here's what I found: {message}"
        
        return message


# Utility functions for agent system

def is_greeting(message: str) -> bool:
    """
    Check if a message is a greeting.
    
    Args:
        message: User message
    
    Returns:
        True if message is a greeting
    """
    greetings = [
        "hi", "hello", "hey", "greetings", "good morning",
        "good afternoon", "good evening", "howdy", "sup"
    ]
    
    message_lower = message.lower().strip()
    
    # Check for exact matches or starts with greeting
    for greeting in greetings:
        if message_lower == greeting or message_lower.startswith(f"{greeting} "):
            return True
    
    return False


def is_farewell(message: str) -> bool:
    """
    Check if a message is a farewell.
    
    Args:
        message: User message
    
    Returns:
        True if message is a farewell
    """
    farewells = [
        "bye", "goodbye", "see you", "farewell", "take care",
        "thanks", "thank you", "thx", "cheers"
    ]
    
    message_lower = message.lower().strip()
    
    for farewell in farewells:
        if farewell in message_lower:
            return True
    
    return False


def is_ambiguous(message: str, confidence_threshold: float = 0.7) -> bool:
    """
    Check if a message is ambiguous and needs clarification.
    
    This is a simple heuristic-based check. In production, you might
    use an LLM to determine ambiguity.
    
    Args:
        message: User message
        confidence_threshold: Confidence threshold for ambiguity
    
    Returns:
        True if message appears ambiguous
    """
    # Heuristics for ambiguity
    ambiguous_patterns = [
        "it", "that", "this", "they", "them",  # Unclear pronouns
        "reset", "fix", "change", "update",  # Vague actions without object
        "not working", "broken", "issue", "problem"  # Vague problems
    ]
    
    message_lower = message.lower()
    
    # Very short messages are often ambiguous
    if len(message.split()) < 3:
        return True
    
    # Check for ambiguous patterns
    for pattern in ambiguous_patterns:
        if pattern in message_lower and len(message.split()) < 6:
            return True
    
    return False
