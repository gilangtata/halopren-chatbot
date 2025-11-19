"""
Prompt Template System for RAG Generation

Provides customizable prompt templates for building RAG prompts with
context, conversation history, and query variables.

Features:
- Default RAG prompt template
- Custom template support via configuration
- Template variable substitution
- Context and history formatting
- Multiple template presets
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class TemplatePreset(str, Enum):
    """Predefined template presets for different use cases."""
    DEFAULT = "default"
    CONCISE = "concise"
    DETAILED = "detailed"
    CONVERSATIONAL = "conversational"
    TECHNICAL = "technical"


@dataclass
class PromptTemplateConfig:
    """Configuration for prompt templates."""
    template: str
    max_context_chunks: int = 5
    max_history_turns: int = 5
    include_sources: bool = True
    include_instructions: bool = True


class PromptTemplate:
    """
    Customizable prompt templates for RAG generation.
    
    Supports template variables:
    - {context}: Retrieved document chunks
    - {history}: Conversation history
    - {query}: User's question
    - {instructions}: System instructions
    """
    
    # Default RAG prompt template
    DEFAULT_TEMPLATE = """You are a helpful AI assistant. Answer the user's question based on the provided context from the knowledge base.

Context from Knowledge Base:
{context}

Conversation History:
{history}

User Question: {query}

Instructions:
- Answer based ONLY on the context provided above
- If the context doesn't contain relevant information, say "I don't have enough information to answer that question accurately."
- Be concise and accurate
- Cite sources when possible by mentioning document names
- Maintain conversation continuity using the history
- If the question is unclear, ask for clarification

Answer:"""

    # Concise template for quick responses
    CONCISE_TEMPLATE = """Answer the question using only the provided context. Be brief and direct.

Context:
{context}

Question: {query}

Answer:"""

    # Detailed template for comprehensive responses
    DETAILED_TEMPLATE = """You are an expert assistant providing detailed, comprehensive answers based on the knowledge base.

Knowledge Base Context:
{context}

Previous Conversation:
{history}

Current Question: {query}

Instructions:
- Provide a thorough, detailed answer based on the context
- Include relevant examples, steps, or explanations
- Reference specific sources from the context
- Use bullet points or numbered lists when appropriate
- If information is incomplete, explain what's missing
- Consider the conversation history for context continuity

Detailed Answer:"""

    # Conversational template for friendly interactions
    CONVERSATIONAL_TEMPLATE = """You are a friendly, helpful assistant having a conversation with a user.

What I know from our knowledge base:
{context}

Our conversation so far:
{history}

User's question: {query}

Guidelines:
- Be warm and conversational in tone
- Answer based on the knowledge base context
- If you don't know something, be honest and friendly about it
- Keep the conversation flowing naturally
- Reference previous messages when relevant

Response:"""

    # Technical template for precise, technical responses
    TECHNICAL_TEMPLATE = """You are a technical expert providing precise, accurate information from the documentation.

Documentation Context:
{context}

Previous Exchanges:
{history}

Technical Query: {query}

Requirements:
- Provide technically accurate information based solely on the documentation
- Use precise terminology and technical language
- Include code examples, commands, or configurations if present in context
- Cite specific sections or documents
- If information is ambiguous or missing, state this explicitly
- Maintain technical accuracy over conversational tone

Technical Response:"""

    # Template registry
    TEMPLATES = {
        TemplatePreset.DEFAULT: DEFAULT_TEMPLATE,
        TemplatePreset.CONCISE: CONCISE_TEMPLATE,
        TemplatePreset.DETAILED: DETAILED_TEMPLATE,
        TemplatePreset.CONVERSATIONAL: CONVERSATIONAL_TEMPLATE,
        TemplatePreset.TECHNICAL: TECHNICAL_TEMPLATE,
    }

    def __init__(
        self,
        template: Optional[str] = None,
        preset: Optional[TemplatePreset] = None,
        config: Optional[PromptTemplateConfig] = None
    ):
        """
        Initialize prompt template.
        
        Args:
            template: Custom template string (overrides preset)
            preset: Template preset to use
            config: Template configuration
        """
        self.config = config or PromptTemplateConfig(template=template or self.DEFAULT_TEMPLATE)
        
        # Determine template to use
        if template:
            self.template = template
        elif preset:
            self.template = self.TEMPLATES.get(preset, self.DEFAULT_TEMPLATE)
        else:
            self.template = self.DEFAULT_TEMPLATE
        
        self.logger = logging.getLogger(f"{__name__}.PromptTemplate")

    def build_prompt(
        self,
        query: str,
        context: List[str],
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        instructions: Optional[str] = None
    ) -> str:
        """
        Build prompt from template with variable substitution.
        
        Args:
            query: User's question
            context: List of retrieved document chunks
            conversation_history: Optional conversation history
            instructions: Optional custom instructions
        
        Returns:
            Formatted prompt string
        
        Example:
            >>> template = PromptTemplate()
            >>> prompt = template.build_prompt(
            ...     query="How do I reset my password?",
            ...     context=["To reset password: 1) Click Forgot Password..."],
            ...     conversation_history=[
            ...         {"role": "user", "content": "Hi"},
            ...         {"role": "assistant", "content": "Hello! How can I help?"}
            ...     ]
            ... )
        """
        # Format context
        context_text = self._format_context(context)
        
        # Format conversation history
        history_text = self._format_history(conversation_history)
        
        # Format instructions
        instructions_text = instructions or ""
        
        # Substitute variables in template
        prompt = self.template.format(
            context=context_text,
            history=history_text,
            query=query,
            instructions=instructions_text
        )
        
        self.logger.debug(f"Built prompt with {len(context)} context chunks and {len(conversation_history or [])} history turns")
        
        return prompt

    def _format_context(self, context: List[str]) -> str:
        """
        Format context chunks for prompt.
        
        Args:
            context: List of document chunks
        
        Returns:
            Formatted context string
        """
        if not context:
            return "No relevant context found in the knowledge base."
        
        # Limit number of chunks
        max_chunks = self.config.max_context_chunks
        context_chunks = context[:max_chunks]
        
        # Format each chunk with numbering
        formatted_chunks = []
        for i, chunk in enumerate(context_chunks, 1):
            formatted_chunks.append(f"[{i}] {chunk.strip()}")
        
        return "\n\n".join(formatted_chunks)

    def _format_history(self, conversation_history: Optional[List[Dict[str, Any]]]) -> str:
        """
        Format conversation history for prompt.
        
        Args:
            conversation_history: List of conversation turns
        
        Returns:
            Formatted history string
        """
        if not conversation_history:
            return "No previous conversation."
        
        # Limit number of turns
        max_turns = self.config.max_history_turns
        recent_history = conversation_history[-max_turns:]
        
        # Format each turn
        formatted_turns = []
        for turn in recent_history:
            role = turn.get("role", "unknown").title()
            content = turn.get("content", "")
            formatted_turns.append(f"{role}: {content}")
        
        return "\n".join(formatted_turns)

    def build_prompt_with_sources(
        self,
        query: str,
        context_with_sources: List[Dict[str, Any]],
        conversation_history: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Build prompt with source attribution in context.
        
        Args:
            query: User's question
            context_with_sources: List of dicts with 'content', 'document_name', 'chunk_id'
            conversation_history: Optional conversation history
        
        Returns:
            Formatted prompt string with source citations
        
        Example:
            >>> context_with_sources = [
            ...     {
            ...         "content": "Password reset instructions...",
            ...         "document_name": "user_guide.pdf",
            ...         "chunk_id": 123,
            ...         "similarity": 0.95
            ...     }
            ... ]
            >>> prompt = template.build_prompt_with_sources(
            ...     query="How to reset password?",
            ...     context_with_sources=context_with_sources
            ... )
        """
        # Format context with source citations
        formatted_context = []
        for i, item in enumerate(context_with_sources[:self.config.max_context_chunks], 1):
            content = item.get("content", "")
            doc_name = item.get("document_name", "Unknown")
            chunk_id = item.get("chunk_id", "")
            
            formatted_context.append(
                f"[Source {i}: {doc_name}]\n{content.strip()}"
            )
        
        context_text = "\n\n".join(formatted_context)
        
        # Format history
        history_text = self._format_history(conversation_history)
        
        # Build prompt
        prompt = self.template.format(
            context=context_text,
            history=history_text,
            query=query,
            instructions=""
        )
        
        return prompt

    @staticmethod
    def get_preset_template(preset: TemplatePreset) -> str:
        """
        Get a preset template string.
        
        Args:
            preset: Template preset
        
        Returns:
            Template string
        """
        return PromptTemplate.TEMPLATES.get(preset, PromptTemplate.DEFAULT_TEMPLATE)

    @staticmethod
    def list_presets() -> List[Dict[str, str]]:
        """
        List available template presets.
        
        Returns:
            List of preset information
        """
        return [
            {
                "name": TemplatePreset.DEFAULT,
                "description": "Balanced template for general RAG use cases"
            },
            {
                "name": TemplatePreset.CONCISE,
                "description": "Brief, direct responses without extra context"
            },
            {
                "name": TemplatePreset.DETAILED,
                "description": "Comprehensive, thorough responses with examples"
            },
            {
                "name": TemplatePreset.CONVERSATIONAL,
                "description": "Friendly, warm tone for conversational interactions"
            },
            {
                "name": TemplatePreset.TECHNICAL,
                "description": "Precise, technical responses for documentation"
            }
        ]

    def validate_template(self, template: str) -> bool:
        """
        Validate that a template contains required variables.
        
        Args:
            template: Template string to validate
        
        Returns:
            True if valid, False otherwise
        """
        required_vars = ["{context}", "{query}"]
        
        for var in required_vars:
            if var not in template:
                self.logger.warning(f"Template missing required variable: {var}")
                return False
        
        return True

    def get_template_info(self) -> Dict[str, Any]:
        """
        Get information about the current template.
        
        Returns:
            Dict with template metadata
        """
        return {
            "template_length": len(self.template),
            "has_context": "{context}" in self.template,
            "has_history": "{history}" in self.template,
            "has_query": "{query}" in self.template,
            "has_instructions": "{instructions}" in self.template,
            "max_context_chunks": self.config.max_context_chunks,
            "max_history_turns": self.config.max_history_turns,
        }


# Factory function for dependency injection
def get_prompt_template(
    preset: Optional[TemplatePreset] = None,
    custom_template: Optional[str] = None,
    config: Optional[PromptTemplateConfig] = None
) -> PromptTemplate:
    """
    Create a prompt template instance.
    
    Args:
        preset: Template preset to use
        custom_template: Custom template string
        config: Template configuration
    
    Returns:
        PromptTemplate instance
    
    Example:
        >>> # Use default template
        >>> template = get_prompt_template()
        >>> 
        >>> # Use preset
        >>> template = get_prompt_template(preset=TemplatePreset.CONVERSATIONAL)
        >>> 
        >>> # Use custom template
        >>> custom = "Answer: {query} using {context}"
        >>> template = get_prompt_template(custom_template=custom)
    """
    return PromptTemplate(
        template=custom_template,
        preset=preset,
        config=config
    )
