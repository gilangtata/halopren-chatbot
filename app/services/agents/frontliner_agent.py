"""
Frontliner Agent for Conversation Orchestration

The Frontliner Agent is the first point of contact for user messages.
It handles greetings, detects ambiguity, requests clarification, and
routes complex queries to the Expert Agent.

Responsibilities:
- Handle greetings and small talk
- Detect ambiguous questions
- Request clarification when needed
- Route to Expert Agent for knowledge-based queries
- Format Expert Agent responses for users
"""

import logging
import json
from typing import List, Dict, Any, Optional

from app.services.agents.base import (
    Agent,
    AgentResponse,
    AgentAction,
    is_greeting,
    is_farewell,
    is_ambiguous
)
from app.services.agents.expert_agent import ExpertAgent
from app.services.llm.base import LLMService

logger = logging.getLogger(__name__)


class FrontlinerAgent(Agent):
    """
    Frontliner Agent for intelligent conversation handling and routing.
    
    The Frontliner Agent acts as an orchestrator, deciding how to handle
    each user message:
    - Simple greetings → Direct response
    - Ambiguous questions → Request clarification
    - Knowledge questions → Route to Expert Agent
    
    Example Usage:
        ```python
        frontliner = FrontlinerAgent(
            llm_service=llm_service,
            expert_agent=expert_agent
        )
        
        response = await frontliner.process_message(
            user_message="Hi there!",
            conversation_history=[],
            project_id=1
        )
        
        print(response.action)  # AgentAction.RESPOND
        print(response.message)  # "Hello! How can I help you today?"
        ```
    """

    # System prompt for Frontliner Agent
    SYSTEM_PROMPT = """You are a friendly frontliner assistant. Your role is to be the first point of contact for users and intelligently route their requests.

Your Responsibilities:

1. GREETINGS & SMALL TALK
   - Respond warmly to greetings (hi, hello, thanks, bye)
   - Keep responses brief and friendly
   - Don't call Expert for simple greetings
   - Examples:
     * "Hi" → "Hello! How can I help you today?"
     * "Thanks" → "You're welcome! Let me know if you need anything else."

2. AMBIGUITY DETECTION
   - Identify unclear or ambiguous questions
   - Check if the question has multiple interpretations
   - Ask clarifying questions when needed
   - Examples of ambiguity:
     * "How do I reset?" → Reset what? Password? Settings? Device?
     * "It's not working" → What's not working? What error do you see?
     * "Tell me about pricing" → Which product? Which plan?

3. EXPERT ROUTING
   - Call Expert Agent for knowledge-based questions
   - Provide clear context to Expert
   - Format Expert's response for the user
   - Examples:
     * "How do I configure the API?" → Call Expert
     * "What are the system requirements?" → Call Expert

4. RESPONSE FORMAT
   Always respond in JSON format:
   {
     "action": "respond" | "clarify" | "call_expert",
     "message": "Your response to user",
     "clarification_needed": "What needs clarification (if action=clarify)",
     "expert_query": "Clarified query for Expert (if action=call_expert)",
     "reasoning": "Why you chose this action"
   }

Guidelines:
- Be concise and friendly
- Prioritize user experience
- Don't over-complicate simple interactions
- Ask for clarification only when truly needed
- Trust the Expert for knowledge questions"""

    def __init__(
        self,
        llm_service: LLMService,
        expert_agent: Optional[ExpertAgent] = None,
        temperature: float = 0.3,
        max_clarification_attempts: int = 2
    ):
        """
        Initialize Frontliner Agent.
        
        Args:
            llm_service: LLM service for decision making
            expert_agent: Optional Expert Agent for routing
            temperature: LLM temperature for consistent routing (default: 0.3)
            max_clarification_attempts: Max clarification rounds (default: 2)
        """
        super().__init__(name="frontliner", llm_service=llm_service)
        self.expert_agent = expert_agent
        self.temperature = temperature
        self.max_clarification_attempts = max_clarification_attempts

    async def process_message(
        self,
        user_message: str,
        conversation_history: List[Dict[str, Any]],
        project_id: int,
        **kwargs
    ) -> AgentResponse:
        """
        Process user message and decide action.
        
        Decision flow:
        1. Check for simple greetings/farewells → Direct response
        2. Analyze message with LLM → Get decision
        3. Execute action:
           - respond: Direct response to user
           - clarify: Request clarification
           - call_expert: Route to Expert Agent
        
        Args:
            user_message: User's message
            conversation_history: Recent conversation context
            project_id: Project ID for context
            **kwargs: Additional parameters
        
        Returns:
            AgentResponse with action and message
        """
        self.logger.info(f"Frontliner Agent processing: '{user_message[:100]}...'")
        
        try:
            # Quick check for simple greetings/farewells
            if is_greeting(user_message):
                return self._handle_greeting(user_message)
            
            if is_farewell(user_message):
                return self._handle_farewell(user_message)
            
            # Build prompt for decision making
            prompt = self._build_decision_prompt(user_message, conversation_history)
            
            # Get Frontliner's decision
            self.logger.debug("Getting Frontliner decision from LLM")
            result = await self.llm_service.generate_response(
                prompt=prompt,
                temperature=self.temperature,
                max_tokens=500
            )
            
            # Parse JSON response
            try:
                decision = json.loads(result.text)
            except json.JSONDecodeError:
                self.logger.warning("Failed to parse LLM response as JSON, using fallback")
                # Fallback: treat as direct response
                decision = {
                    "action": "respond",
                    "message": result.text,
                    "reasoning": "Fallback response (JSON parse failed)"
                }
            
            # Execute action based on decision
            action = decision.get("action", "respond")
            
            if action == "respond":
                return self._handle_direct_response(decision)
            
            elif action == "clarify":
                return self._handle_clarification(decision, conversation_history)
            
            elif action == "call_expert":
                return await self._handle_expert_routing(
                    decision=decision,
                    user_message=user_message,
                    conversation_history=conversation_history,
                    project_id=project_id,
                    **kwargs
                )
            
            else:
                # Unknown action, fallback to direct response
                self.logger.warning(f"Unknown action: {action}")
                return AgentResponse(
                    agent=self.name,
                    action=AgentAction.RESPOND,
                    message="I'm here to help! Could you please rephrase your question?",
                    metadata={"unknown_action": action}
                )
            
        except Exception as e:
            self.logger.error(f"Frontliner Agent processing failed: {str(e)}", exc_info=True)
            return self._build_error_response(
                "I encountered an error. Please try again.",
                exception=e
            )

    def _build_decision_prompt(
        self,
        user_message: str,
        conversation_history: List[Dict[str, Any]]
    ) -> str:
        """
        Build prompt for Frontliner decision making.
        
        Args:
            user_message: User's message
            conversation_history: Recent conversation context
        
        Returns:
            Formatted prompt string
        """
        # Format conversation history (last 5 turns)
        history_text = ""
        if conversation_history:
            recent_history = conversation_history[-5:]
            history_lines = []
            for turn in recent_history:
                role = turn.get("role", "unknown").title()
                content = turn.get("content", "")
                history_lines.append(f"{role}: {content}")
            history_text = "\n".join(history_lines)
        
        prompt = f"""{self.SYSTEM_PROMPT}

Conversation History:
{history_text or "No previous conversation"}

User Message: {user_message}

Analyze the message and decide the appropriate action. Respond in JSON format."""
        
        return prompt

    def _handle_greeting(self, message: str) -> AgentResponse:
        """
        Handle simple greeting messages.
        
        Args:
            message: User's greeting message
        
        Returns:
            AgentResponse with greeting response
        """
        greetings_responses = [
            "Hello! How can I help you today?",
            "Hi there! What can I assist you with?",
            "Hey! I'm here to help. What do you need?",
        ]
        
        # Simple selection based on message length
        response_message = greetings_responses[len(message) % len(greetings_responses)]
        
        self._log_decision(
            action=AgentAction.RESPOND,
            reasoning="Simple greeting detected"
        )
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.RESPOND,
            message=response_message,
            reasoning="Simple greeting detected"
        )

    def _handle_farewell(self, message: str) -> AgentResponse:
        """
        Handle farewell messages.
        
        Args:
            message: User's farewell message
        
        Returns:
            AgentResponse with farewell response
        """
        if "thank" in message.lower():
            response_message = "You're welcome! Feel free to ask if you need anything else."
        else:
            response_message = "Goodbye! Have a great day!"
        
        self._log_decision(
            action=AgentAction.RESPOND,
            reasoning="Farewell detected"
        )
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.RESPOND,
            message=response_message,
            reasoning="Farewell detected"
        )

    def _handle_direct_response(self, decision: Dict[str, Any]) -> AgentResponse:
        """
        Handle direct response action.
        
        Args:
            decision: Decision dict from LLM
        
        Returns:
            AgentResponse with direct message
        """
        message = decision.get("message", "I'm here to help! What can I do for you?")
        reasoning = decision.get("reasoning", "Direct response")
        
        self._log_decision(
            action=AgentAction.RESPOND,
            reasoning=reasoning
        )
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.RESPOND,
            message=message,
            reasoning=reasoning
        )

    def _handle_clarification(
        self,
        decision: Dict[str, Any],
        conversation_history: List[Dict[str, Any]]
    ) -> AgentResponse:
        """
        Handle clarification request action.
        
        Args:
            decision: Decision dict from LLM
            conversation_history: Recent conversation context
        
        Returns:
            AgentResponse requesting clarification
        """
        message = decision.get("message", "Could you please provide more details?")
        clarification_needed = decision.get("clarification_needed", "More context needed")
        reasoning = decision.get("reasoning", "Ambiguous question")
        
        # Check if we've asked for clarification too many times
        clarification_count = sum(
            1 for turn in conversation_history[-5:]
            if turn.get("role") == "assistant" and "clarif" in turn.get("content", "").lower()
        )
        
        if clarification_count >= self.max_clarification_attempts:
            # Too many clarification attempts, provide helpful fallback
            message = (
                "I'm having trouble understanding your question. "
                "Could you try rephrasing it or asking something more specific?"
            )
        
        self._log_decision(
            action=AgentAction.CLARIFY,
            reasoning=reasoning,
            metadata={"clarification_needed": clarification_needed}
        )
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.CLARIFY,
            message=message,
            metadata={
                "clarification_needed": clarification_needed,
                "clarification_count": clarification_count
            },
            reasoning=reasoning
        )

    async def _handle_expert_routing(
        self,
        decision: Dict[str, Any],
        user_message: str,
        conversation_history: List[Dict[str, Any]],
        project_id: int,
        **kwargs
    ) -> AgentResponse:
        """
        Handle routing to Expert Agent.
        
        Args:
            decision: Decision dict from LLM
            user_message: Original user message
            conversation_history: Recent conversation context
            project_id: Project ID
            **kwargs: Additional parameters for Expert
        
        Returns:
            AgentResponse with Expert's answer (formatted)
        """
        # Check if Expert Agent is available
        if not self.expert_agent:
            self.logger.warning("Expert Agent not available, providing fallback")
            return AgentResponse(
                agent=self.name,
                action=AgentAction.RESPOND,
                message="I'll help you with that. Let me search for information...",
                metadata={"expert_unavailable": True}
            )
        
        # Get clarified query for Expert
        expert_query = decision.get("expert_query", user_message)
        reasoning = decision.get("reasoning", "Knowledge-based question")
        
        self.logger.info(f"Routing to Expert Agent with query: '{expert_query[:100]}...'")
        
        # Call Expert Agent
        expert_response = await self.expert_agent.process_query(
            query=expert_query,
            conversation_history=conversation_history,
            project_id=project_id,
            **kwargs
        )
        
        # Format Expert's response for user
        formatted_message = await self._format_expert_response(
            expert_response=expert_response,
            original_query=user_message
        )
        
        self._log_decision(
            action=AgentAction.CALL_EXPERT,
            reasoning=reasoning,
            metadata={
                "expert_query": expert_query,
                "num_sources": len(expert_response.sources) if expert_response.sources else 0
            }
        )
        
        return AgentResponse(
            agent=self.name,
            action=AgentAction.RESPOND,
            message=formatted_message,
            sources=expert_response.sources,
            metadata={
                "expert_called": True,
                "expert_query": expert_query,
                "expert_metadata": expert_response.metadata
            },
            reasoning=f"Routed to Expert: {reasoning}"
        )

    async def _format_expert_response(
        self,
        expert_response: AgentResponse,
        original_query: str
    ) -> str:
        """
        Format Expert's response with friendly tone.
        
        Args:
            expert_response: Response from Expert Agent
            original_query: Original user query
        
        Returns:
            Formatted message string
        """
        # If Expert had no context, return as-is
        if expert_response.metadata and expert_response.metadata.get("no_context"):
            return expert_response.message
        
        # If Expert had an error, return as-is
        if expert_response.action == AgentAction.ERROR:
            return expert_response.message
        
        # Format with friendly opening if appropriate
        expert_message = expert_response.message
        
        # Check if message already has a friendly opening
        friendly_openings = ["here's", "sure", "of course", "certainly", "absolutely"]
        has_friendly_opening = any(
            expert_message.lower().startswith(opening)
            for opening in friendly_openings
        )
        
        if not has_friendly_opening and len(expert_message) > 50:
            # Add a brief friendly opening
            expert_message = f"Here's what I found: {expert_message}"
        
        return expert_message

    def set_expert_agent(self, expert_agent: ExpertAgent):
        """
        Set or update the Expert Agent.
        
        Args:
            expert_agent: Expert Agent instance
        """
        self.expert_agent = expert_agent
        self.logger.info("Expert Agent updated")

    def set_temperature(self, temperature: float):
        """
        Update LLM temperature for decision making.
        
        Args:
            temperature: LLM temperature (0.0-1.0)
        """
        self.temperature = temperature
        self.logger.info(f"Updated temperature to {temperature}")

    def get_config(self) -> Dict[str, Any]:
        """
        Get current Frontliner Agent configuration.
        
        Returns:
            Dict with configuration parameters
        """
        return {
            "agent": self.name,
            "temperature": self.temperature,
            "max_clarification_attempts": self.max_clarification_attempts,
            "has_expert_agent": self.expert_agent is not None,
            "llm_model": self.llm_service.get_model_name(),
            "llm_provider": self.llm_service.get_provider_name()
        }
