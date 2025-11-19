# Multi-Agent System Documentation

## Overview

The RAG Factory Template includes an optional multi-agent system that provides intelligent conversation handling and improved user experience. The system uses a two-tier architecture with **Frontliner Agent** and **Expert Agent**.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    User Message Flow                             │
└─────────────────────────────────────────────────────────────────┘

User: "Hi, how do I reset my password?"
  │
  ▼
┌─────────────────────────────────────────────────────────────────┐
│ FRONTLINER AGENT (Orchestrator)                                  │
│ • Handles greetings and small talk                               │
│ • Clarifies ambiguous questions                                  │
│ • Decides if Expert Agent is needed                              │
│ • Formats final response to user                                 │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ├─ Simple greeting? → Direct response
                         │  "Hello! How can I help you today?"
                         │
                         ├─ Ambiguous? → Ask clarification
                         │  "Are you asking about email or mobile app?"
                         │
                         └─ Needs knowledge? → Call Expert Agent
                                              │
                                              ▼
                         ┌─────────────────────────────────────────┐
                         │ EXPERT AGENT (RAG Specialist)           │
                         │ • Receives clarified context            │
                         │ • Performs vector search                │
                         │ • Generates knowledge-based answer      │
                         │ • Returns answer with sources           │
                         └────────────────┬────────────────────────┘
                                          │
                                          ▼
                         ┌─────────────────────────────────────────┐
                         │ FRONTLINER AGENT (Final Formatting)     │
                         │ • Receives Expert's answer              │
                         │ • Adds friendly tone                    │
                         │ • Formats for user                      │
                         │ • Sends to user                         │
                         └─────────────────────────────────────────┘
                                          │
                                          ▼
User: "To reset password: 1) Click 'Forgot Password'..."
```

## Operational Modes

### 1. Direct Mode (Single Agent)

**When to use:**
- Simple use cases
- Always need RAG
- Performance critical
- Minimal conversation

**How it works:**
- All queries go directly to Expert Agent
- Expert performs RAG and generates response
- No greeting handling or ambiguity detection

**Configuration:**
```bash
ENABLE_MULTI_AGENT=false
```

### 2. Multi-Agent Mode (Two-Tier System)

**When to use:**
- Customer service applications
- Complex conversations
- Need clarification handling
- Better user experience

**How it works:**
- Frontliner Agent receives all messages
- Handles greetings, farewells, small talk
- Detects ambiguous questions and requests clarification
- Routes knowledge questions to Expert Agent
- Formats Expert's responses with friendly tone

**Configuration:**
```bash
ENABLE_MULTI_AGENT=true
```

## Agent Components

### Frontliner Agent

**Responsibilities:**
1. **Greeting Handler**: Respond to hi, hello, thanks, bye
2. **Intent Classifier**: Determine if question needs Expert
3. **Ambiguity Detector**: Identify unclear questions
4. **Clarification Manager**: Ask follow-up questions
5. **Response Formatter**: Polish Expert's answer for user
6. **Conversation Router**: Decide agent workflow

**Configuration:**
```bash
# Frontliner Agent Settings
FRONTLINER_TEMPERATURE=0.3        # Lower for consistent routing
CLARIFICATION_MAX_ATTEMPTS=2      # Max clarification rounds
AMBIGUITY_THRESHOLD=0.7           # Confidence threshold
```

**Example Interactions:**

```python
# Greeting
User: "Hi there!"
Frontliner: "Hello! How can I help you today?"
# Action: RESPOND (no Expert needed)

# Ambiguous Question
User: "How do I reset?"
Frontliner: "I'd be happy to help you with resetting. Could you please clarify what you'd like to reset? For example: password, account settings, or device?"
# Action: CLARIFY

# Knowledge Question
User: "What are the API rate limits?"
Frontliner: [Routes to Expert] → [Formats response]
# Action: CALL_EXPERT
```

### Expert Agent

**Responsibilities:**
1. **Vector Search**: Retrieve relevant context from knowledge base
2. **RAG Generation**: Generate accurate answers based on context
3. **Source Citation**: Include document references
4. **Factual Accuracy**: Maintain high accuracy with lower temperature

**Configuration:**
```bash
# Expert Agent Settings
EXPERT_TEMPERATURE=0.3            # Lower for factual accuracy
EXPERT_TOP_K=5                    # Number of chunks to retrieve
EXPERT_MIN_SIMILARITY=0.7         # Minimum similarity threshold
```

**Example Interaction:**

```python
# Expert receives clarified query from Frontliner
Query: "How do I reset my password?"

# Expert performs RAG:
# 1. Vector search → Retrieves 5 relevant chunks
# 2. Builds prompt with context
# 3. Generates response with LLM
# 4. Returns structured response with sources

Response: {
    "agent": "expert",
    "action": "respond",
    "message": "To reset your password: 1) Click 'Forgot Password'...",
    "sources": [
        {
            "document_name": "user_guide.pdf",
            "chunk_id": 123,
            "similarity_score": 0.95
        }
    ]
}
```

### Agent Orchestrator

**Responsibilities:**
1. **Agent Initialization**: Create and configure agents
2. **Mode Switching**: Toggle between direct and multi-agent modes
3. **Message Routing**: Route messages to appropriate agents
4. **Conversation Management**: Integrate with conversation service
5. **Decision Logging**: Track agent decisions for monitoring

**Usage:**

```python
from app.services.agents import AgentOrchestrator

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

## Configuration Guide

### Environment Variables

```bash
# ============================================================================
# Multi-Agent Configuration
# ============================================================================

# Enable/Disable Multi-Agent System
ENABLE_MULTI_AGENT=true              # true = multi-agent, false = direct mode

# Frontliner Agent Configuration
FRONTLINER_TEMPERATURE=0.3           # LLM temperature (0.0-1.0)
                                     # Lower = more consistent routing
                                     # Recommended: 0.3

CLARIFICATION_MAX_ATTEMPTS=2         # Max clarification rounds
                                     # Prevents endless clarification loops
                                     # Recommended: 2

AMBIGUITY_THRESHOLD=0.7              # Confidence threshold for clarity
                                     # Higher = more strict ambiguity detection
                                     # Recommended: 0.7

# Expert Agent Configuration
EXPERT_TEMPERATURE=0.3               # LLM temperature for responses
                                     # Lower = more factual, less creative
                                     # Recommended: 0.3

EXPERT_TOP_K=5                       # Number of chunks to retrieve
                                     # More chunks = more context, slower
                                     # Recommended: 5

EXPERT_MIN_SIMILARITY=0.7            # Minimum similarity threshold
                                     # Higher = more relevant, fewer results
                                     # Recommended: 0.7
```

### Runtime Configuration

```python
# Switch modes at runtime
orchestrator.switch_mode(enable_multi_agent=True)

# Update Expert Agent configuration
orchestrator.update_expert_config(
    top_k=10,
    similarity_threshold=0.8,
    temperature=0.2
)

# Update Frontliner Agent configuration
orchestrator.update_frontliner_config(
    temperature=0.5,
    max_clarification_attempts=3
)

# Get current configuration
config = orchestrator.get_config()
print(config)
```

## Use Cases

### Use Case 1: Customer Support Bot

**Scenario:** Customer service chatbot for a SaaS product

**Configuration:**
```bash
ENABLE_MULTI_AGENT=true
FRONTLINER_TEMPERATURE=0.3
EXPERT_TEMPERATURE=0.3
CLARIFICATION_MAX_ATTEMPTS=2
```

**Benefits:**
- Handles greetings naturally
- Clarifies vague questions ("it's not working" → "what's not working?")
- Provides accurate answers from documentation
- Friendly, conversational tone

### Use Case 2: Technical Documentation Assistant

**Scenario:** API documentation assistant for developers

**Configuration:**
```bash
ENABLE_MULTI_AGENT=true
FRONTLINER_TEMPERATURE=0.2
EXPERT_TEMPERATURE=0.2
EXPERT_TOP_K=10
EXPERT_MIN_SIMILARITY=0.8
```

**Benefits:**
- Precise, technical responses
- High accuracy with strict similarity threshold
- More context with higher top_k
- Clarifies ambiguous technical terms

### Use Case 3: Simple Q&A System

**Scenario:** Basic question-answering system

**Configuration:**
```bash
ENABLE_MULTI_AGENT=false
EXPERT_TEMPERATURE=0.3
EXPERT_TOP_K=5
```

**Benefits:**
- Faster response time
- Simpler architecture
- Direct RAG for all queries
- Lower resource usage

## Performance Considerations

### Multi-Agent Mode

**Pros:**
- Better user experience
- Handles edge cases (greetings, ambiguity)
- More natural conversations
- Reduces unnecessary RAG calls

**Cons:**
- Slightly slower (extra LLM call for routing)
- More complex
- Higher token usage

**Performance Impact:**
- Additional ~200-500ms for Frontliner decision
- ~50-100 tokens per routing decision
- Saves RAG calls for greetings (~1-2 seconds)

### Direct Mode

**Pros:**
- Faster response time
- Simpler architecture
- Lower token usage
- Predictable behavior

**Cons:**
- No greeting handling
- No ambiguity detection
- Less natural conversations
- Always performs RAG

**Performance:**
- Single RAG call per query
- ~1-2 seconds per response
- Predictable token usage

## Monitoring and Debugging

### Agent Decision Logging

All agent decisions are logged with reasoning:

```python
# Example log output
INFO: Frontliner Agent decision: call_expert - Knowledge-based question
INFO: Expert Agent completed: 1234 chars, 5 sources
INFO: Message processed successfully: agent=frontliner, action=respond, sources=5
```

### Health Check

```python
# Check agent system health
health = await orchestrator.health_check()
print(health)

# Output:
{
    "orchestrator": "healthy",
    "mode": "multi_agent",
    "llm_service": "healthy",
    "agents": {
        "expert": "initialized",
        "frontliner": "initialized"
    }
}
```

### Statistics

```python
# Get orchestrator statistics
stats = orchestrator.get_stats()
print(stats)

# Output:
{
    "mode": "multi_agent",
    "has_expert_agent": true,
    "has_frontliner_agent": true,
    "config": {
        "expert_agent": {...},
        "frontliner_agent": {...}
    }
}
```

## Best Practices

### 1. Choose the Right Mode

- **Use Multi-Agent** for customer-facing applications
- **Use Direct Mode** for internal tools or simple Q&A

### 2. Tune Temperature

- **Lower (0.2-0.3)**: Technical documentation, factual accuracy
- **Medium (0.4-0.6)**: Balanced responses
- **Higher (0.7-0.9)**: Creative, conversational responses

### 3. Adjust Retrieval Parameters

- **Higher top_k (7-10)**: Complex questions needing more context
- **Lower top_k (3-5)**: Simple questions, faster responses
- **Higher similarity (0.8-0.9)**: Strict relevance, fewer results
- **Lower similarity (0.6-0.7)**: More lenient, more results

### 4. Monitor Clarification Loops

- Set `CLARIFICATION_MAX_ATTEMPTS=2` to prevent endless loops
- Monitor clarification frequency in logs
- Adjust `AMBIGUITY_THRESHOLD` if too many/few clarifications

### 5. Test Both Modes

- Test your use case in both modes
- Measure response time and quality
- Choose based on your requirements

## Troubleshooting

### Issue: Too Many Clarification Requests

**Solution:**
```bash
# Increase ambiguity threshold (less strict)
AMBIGUITY_THRESHOLD=0.8

# Reduce max attempts
CLARIFICATION_MAX_ATTEMPTS=1
```

### Issue: Responses Not Accurate Enough

**Solution:**
```bash
# Lower temperature for more factual responses
EXPERT_TEMPERATURE=0.2

# Increase similarity threshold
EXPERT_MIN_SIMILARITY=0.8

# Increase context
EXPERT_TOP_K=10
```

### Issue: Slow Response Time

**Solution:**
```bash
# Switch to direct mode
ENABLE_MULTI_AGENT=false

# Reduce context
EXPERT_TOP_K=3

# Increase similarity threshold (fewer results)
EXPERT_MIN_SIMILARITY=0.8
```

### Issue: Frontliner Not Routing to Expert

**Solution:**
```bash
# Lower Frontliner temperature (more consistent)
FRONTLINER_TEMPERATURE=0.2

# Check LLM provider is working
# Verify GOOGLE_API_KEY or other LLM API key is set
```

## API Integration

### Using with Generation Service

```python
from app.services.generation_service import GenerationService
from app.services.agents import AgentOrchestrator

# Option 1: Use GenerationService (simpler)
generation_service = GenerationService(
    session=session,
    llm_service=llm_service,
    retrieval_service=retrieval_service,
    conversation_service=conversation_service
)

response = await generation_service.generate_rag_response(
    query="How do I reset my password?",
    project_id=1,
    conversation_id=conversation_id
)

# Option 2: Use AgentOrchestrator (more control)
orchestrator = AgentOrchestrator(
    session=session,
    llm_service=llm_service,
    retrieval_service=retrieval_service,
    conversation_service=conversation_service,
    enable_multi_agent=True
)

response = await orchestrator.process_message(
    user_message="How do I reset my password?",
    project_id=1,
    conversation_id=conversation_id
)
```

## Extending the Agent System

### Adding Custom Agents

```python
from app.services.agents.base import Agent, AgentResponse, AgentAction

class CustomAgent(Agent):
    """Custom agent for specialized tasks."""
    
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
            message="Custom response",
            reasoning="Custom logic applied"
        )
```

### Custom Routing Logic

```python
# Extend Frontliner Agent with custom routing
class CustomFrontlinerAgent(FrontlinerAgent):
    async def process_message(self, user_message, conversation_history, project_id, **kwargs):
        # Add custom routing logic
        if "urgent" in user_message.lower():
            # Route to priority Expert
            return await self.expert_agent.process_query(
                query=user_message,
                conversation_history=conversation_history,
                project_id=project_id,
                top_k=10  # More context for urgent queries
            )
        
        # Default routing
        return await super().process_message(
            user_message, conversation_history, project_id, **kwargs
        )
```

## Conclusion

The multi-agent system provides a flexible, intelligent conversation handling layer for RAG applications. Choose the mode that best fits your use case, tune the configuration for optimal performance, and monitor agent decisions to continuously improve the system.

For more information, see:
- [Generation Service Documentation](./GENERATION_SERVICE.md)
- [Prompt Template Documentation](./PROMPT_TEMPLATES.md)
- [API Reference](./API_REFERENCE.md)
