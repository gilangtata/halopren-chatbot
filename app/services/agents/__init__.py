"""
Multi-Agent System for RAG

Provides a two-tier agent architecture with Frontliner and Expert agents
for intelligent conversation handling and RAG operations.

Components:
- Agent base classes and interfaces
- Frontliner Agent (greeting handling, ambiguity detection, routing)
- Expert Agent (RAG operations, knowledge-based responses)
- Agent Orchestrator (coordination and mode switching)
"""

from app.services.agents.base import Agent, AgentResponse, AgentAction
from app.services.agents.expert_agent import ExpertAgent
from app.services.agents.frontliner_agent import FrontlinerAgent
from app.services.agents.orchestrator import AgentOrchestrator

__all__ = [
    "Agent",
    "AgentResponse",
    "AgentAction",
    "ExpertAgent",
    "FrontlinerAgent",
    "AgentOrchestrator",
]
