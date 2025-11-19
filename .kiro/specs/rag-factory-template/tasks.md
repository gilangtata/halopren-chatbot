# Implementation Plan - RAG Factory Template

## Overview

This implementation plan transforms the existing Qelas AI codebase into a modular, reusable RAG Factory Template. The plan is organized into discrete, incremental tasks that build upon each other.

## Task List

- [x] 1. Project foundation and configuration refactoring





  - Rename all Qelas AI references to generic "RAG Factory" naming
  - Refactor configuration system to use environment-driven settings
  - Update Docker Compose and Makefile with generic naming
  - Create comprehensive .env.example with all configuration options
  - _Requirements: 12.1, 12.2, 6.1, 6.2_
-

- [x] 2. Database schema updates for multi-project support




  - [x] 2.1 Create projects table with configuration JSON field


    - Add migration for projects table
    - Include slug, name, description, config fields
    - Add is_active flag and timestamps
    - _Requirements: 10.1, 14.1, 14.2_
  
  - [x] 2.2 Add project_id foreign keys to existing tables


    - Update documents table with project_id
    - Update document_chunks table with project_id
    - Create indexes for project-based queries
    - _Requirements: 10.2, 10.3_
  
  - [x] 2.3 Create API keys table for authentication


    - Add api_keys table with key_hash, key_prefix, project_id
    - Include expiration, rate_limit_override fields
    - Add indexes for fast key lookup
    - _Requirements: 2.1, 2.3, 2.4_

- [x] 3. API key authentication system




  - [x] 3.1 Implement API key generation and hashing


    - Create generate_api_key() utility function
    - Use bcrypt for secure key hashing
    - Generate key_prefix for fast lookup
    - _Requirements: 2.1, 2.5_
  
  - [x] 3.2 Create API key authentication middleware


    - Extract API key from X-API-Key or Authorization header
    - Validate key against database (prefix lookup + hash verify)
    - Load associated project into request.state
    - Update last_used_at timestamp
    - _Requirements: 2.2, 2.3_
  
  - [x] 3.3 Implement API key management endpoints


    - POST /api/v1/projects/{id}/api-keys (create)
    - GET /api/v1/projects/{id}/api-keys (list)
    - DELETE /api/v1/projects/{id}/api-keys/{key_id} (revoke)
    - PATCH /api/v1/projects/{id}/api-keys/{key_id} (update)
    - _Requirements: 2.4, 2.6_
  
  - [x] 3.4 Add development mode with auth bypass


    - Check DISABLE_AUTH environment variable
    - Skip authentication if enabled
    - Log warning when auth is disabled
    - _Requirements: 2.7_
-

- [x] 4. Storage backend abstraction layer



  - [x] 4.1 Create abstract StorageBackend interface


    - Define upload_file, download_file, delete_file methods
    - Add get_presigned_url and check_health methods
    - Document interface in docstrings
    - _Requirements: 3.1, 1.2_
  
  - [x] 4.2 Implement MinIO storage backend


    - Create MinIOStorage class implementing StorageBackend
    - Use existing MinIO client code
    - Add connection pooling and error handling
    - _Requirements: 3.2, 3.3_
  
  - [x] 4.3 Implement S3 storage backend


    - Create S3Storage class implementing StorageBackend
    - Support AWS S3, IDCloudHost, DigitalOcean Spaces
    - Use boto3 for S3 operations
    - _Requirements: 3.2, 3.4_
  
  - [x] 4.4 Create storage factory and configuration


    - Implement get_storage_backend() factory function
    - Read STORAGE_BACKEND from environment
    - Add storage health check to /health endpoint
    - Update Docker Compose with storage profiles
    - _Requirements: 3.1, 3.5, 3.6_

- [x] 5. Project management system




  - [x] 5.1 Create Project model and repository


    - Implement Project SQLAlchemy model
    - Create ProjectRepository with CRUD operations
    - Add project slug generation utility
    - _Requirements: 10.1, 10.4_
  
  - [x] 5.2 Implement project CRUD endpoints


    - POST /api/v1/projects (create)
    - GET /api/v1/projects (list)
    - GET /api/v1/projects/{id} (get)
    - PATCH /api/v1/projects/{id} (update)
    - DELETE /api/v1/projects/{id} (delete)
    - _Requirements: 10.5_
  
  - [x] 5.3 Add project isolation to document operations


    - Filter documents by project_id in all queries
    - Validate project_id matches API key's project
    - Update document upload to require project_id
    - _Requirements: 10.2, 10.3_
  
  - [x] 5.4 Implement project-level configuration overrides


    - Load project config from database
    - Merge with global defaults
    - Apply to chunking, embedding, generation
    - _Requirements: 10.4_

- [x] 6. Conversation management system





  - [x] 6.1 Create conversation database schema


    - Add conversations table with platform fields
    - Add conversation_turns table for history
    - Create indexes for fast conversation lookup
    - Add migration for conversation tables
    - _Requirements: 17.1, 17.2, 17.4_
  
  - [x] 6.2 Implement ConversationService


    - Create get_or_create_conversation() method
    - Implement get_history() with configurable limit
    - Add add_turn() for saving user/assistant messages
    - Implement clear_history() and archive functionality
    - _Requirements: 17.1, 17.3, 17.6, 17.8_
  
  - [x] 6.3 Create conversation management endpoints


    - GET /api/v1/conversations/{id} (get conversation)
    - GET /api/v1/conversations/{id}/history (get history)
    - DELETE /api/v1/conversations/{id}/history (clear history)
    - PATCH /api/v1/conversations/{id} (update metadata)
    - _Requirements: 17.5, 17.7_
-

- [x] 7. LLM service abstraction and implementations



  - [x] 7.1 Create abstract LLMService interface


    - Define generate_response() method
    - Add stream_response() for streaming
    - Include check_health() method
    - Document interface with examples
    - _Requirements: 16.1, 16.5, 1.2_
  
  - [x] 7.2 Implement Gemini LLM service (default)


    - Create GeminiLLMService class
    - Use google-generativeai library
    - Support both sync and streaming responses
    - Add error handling and retries
    - _Requirements: 16.2, 16.8_
  
  - [x] 7.3 Implement OpenAI LLM service


    - Create OpenAILLMService class
    - Use openai library
    - Support GPT-4 and GPT-3.5 models
    - _Requirements: 16.1_
  
  - [x] 7.4 Implement Anthropic Claude LLM service


    - Create ClaudeLLMService class
    - Use anthropic library
    - Support Claude 3 models
    - _Requirements: 16.1_
  
  - [x] 7.5 Create LLM factory and configuration


    - Implement get_llm_service() factory function
    - Read LLM_PROVIDER and LLM_MODEL from environment
    - Add LLM health check to /health endpoint
    - _Requirements: 16.3_
-

- [x] 8. RAG generation pipeline



  - [x] 8.1 Create prompt template system


    - Implement PromptTemplate class
    - Define default RAG prompt template
    - Support custom templates via configuration
    - Add template variables (context, history, query)
    - _Requirements: 16.6_
  
  - [x] 8.2 Implement RAG generation service


    - Create GenerationService class
    - Implement generate_rag_response() method
    - Integrate retrieval, conversation, and LLM services
    - Build prompts with context and history
    - Save conversation turns after generation
    - _Requirements: 16.4, 17.3_
  
  - [x] 8.3 Add source attribution to responses

    - Include retrieved chunk IDs in response
    - Return document metadata with sources
    - Add similarity scores to sources
    - _Requirements: 16.7_
  
  - [x] 8.4 Implement streaming response support

    - Add streaming mode to generation service
    - Use async generators for token streaming
    - Handle streaming errors gracefully
    - _Requirements: 16.5_

- [x] 8.5 Multi-agent system (optional feature)

  - [x] 8.5.1 Create agent base classes and interfaces


    - Define AgentResponse dataclass
    - Create abstract Agent interface
    - Document agent communication protocol
    - _Requirements: 20.1, 1.2_
  
  - [x] 8.5.2 Implement Expert Agent


    - Create ExpertAgent class
    - Implement RAG query processing
    - Build expert system prompt
    - Add source citation logic
    - Return structured responses with metadata
    - _Requirements: 20.7, 20.8_
  
  - [x] 8.5.3 Implement Frontliner Agent


    - Create FrontlinerAgent class
    - Implement greeting detection and handling
    - Add ambiguity detection logic
    - Implement clarification request generation
    - Add Expert Agent routing logic
    - Implement response formatting
    - _Requirements: 20.4, 20.5, 20.6, 20.9_
  
  - [x] 8.5.4 Create Agent Orchestrator


    - Implement AgentOrchestrator class
    - Add mode switching (direct vs multi-agent)
    - Integrate with conversation service
    - Handle agent coordination
    - Add agent decision logging
    - _Requirements: 20.2, 20.3, 20.10, 20.12_
  
  - [x] 8.5.5 Add agent configuration


    - Add ENABLE_MULTI_AGENT environment variable
    - Configure agent temperatures
    - Add ambiguity threshold settings
    - Configure clarification limits
    - Document agent configuration options
    - _Requirements: 20.2, 20.11_


- [x] 9. Generic chat API endpoint



  - [x] 9.1 Create chat request/response schemas


    - Define ChatRequest Pydantic model
    - Define ChatResponse with sources and metadata
    - Add streaming support flag
    - _Requirements: 19.2, 19.4_
  
  - [x] 9.2 Implement chat API endpoint


    - POST /api/v1/projects/{id}/chat
    - Support both sync and streaming modes
    - Validate API key and project access
    - Apply rate limiting
    - _Requirements: 19.1, 19.3, 19.6, 19.7_
  
  - [x] 9.3 Add Server-Sent Events for streaming


    - Implement SSE response format
    - Stream tokens as they're generated
    - Send final metadata after completion
    - _Requirements: 19.5_
  
  - [x] 9.4 Update OpenAPI documentation


    - Document chat endpoint with examples
    - Add streaming response documentation
    - Include conversation_id parameter docs
    - _Requirements: 19.8_

- [ ] 10. Platform adapter system





  - [x] 10.1 Create abstract PlatformAdapter interface


    - Define send_message() method
    - Add send_typing_action() method
    - Include handle_webhook() method
    - Document interface for custom adapters
    - _Requirements: 18.1, 18.8, 1.2_
  
  - [x] 10.2 Implement Telegram Bot adapter


    - Create TelegramAdapter class
    - Use python-telegram-bot library
    - Implement webhook handling
    - Support Markdown formatting
    - _Requirements: 18.2, 18.5_
  
  - [x] 10.3 Implement WhatsApp Business adapter

    - Create WhatsAppAdapter class
    - Use WhatsApp Business API
    - Implement webhook handling and verification
    - Handle message types (text, media)
    - _Requirements: 18.3, 18.5_
  
  - [x] 10.4 Create unified message handler


    - Implement MessageHandler class
    - Route messages to appropriate platform adapter
    - Integrate with conversation and generation services
    - Handle errors and send fallback messages
    - _Requirements: 18.4_
-

- [ ] 11. Platform webhook endpoints




  - [x] 11.1 Create Telegram webhook endpoint


    - POST /api/v1/webhooks/telegram/{project_id}
    - Validate Telegram webhook signature
    - Parse incoming messages
    - Trigger async message handling
    - _Requirements: 18.2, 18.6_
  
  - [x] 11.2 Create WhatsApp webhook endpoint

    - POST /api/v1/webhooks/whatsapp/{project_id}
    - GET /api/v1/webhooks/whatsapp/{project_id} (verification)
    - Validate WhatsApp webhook signature
    - Parse incoming messages
    - Trigger async message handling
    - _Requirements: 18.3, 18.6_
  
  - [x] 11.3 Add platform configuration management


    - Store platform credentials per project
    - Encrypt sensitive credentials
    - Provide endpoints for platform setup
    - _Requirements: 18.7_
-

- [-] 12. Documentation and customization guide


  - [x] 12.1 Update main README.md


    - Rewrite for template usage
    - Add quick start guide
    - Include architecture overview
    - Document all features
    - _Requirements: 9.1, 12.1_
  
  - [x] 12.2 Create CUSTOMIZATION_GUIDE.md


    - Document common customization scenarios
    - Provide code examples for extensions
    - Explain configuration options
    - Include deployment guides
    - _Requirements: 9.2, 9.4_
  
  - [ ] 12.3 Create API_REFERENCE.md
    - Document all API endpoints
    - Include request/response examples
    - Add authentication guide
    - Document rate limits
    - _Requirements: 9.3_
  
  - [ ] 12.4 Create DEPLOYMENT.md
    - Docker deployment guide
    - Kubernetes deployment guide
    - Cloud platform guides (AWS, GCP, Azure)
    - Environment configuration guide
    - _Requirements: 9.5_
  
  - [ ] 12.5 Add inline code documentation
    - Mark extension points with comments
    - Document customization areas
    - Add examples in docstrings
    - _Requirements: 9.3, 12.4_
-

- [ ] 13. Testing infrastructure

  - [x] 13.1 Create test fixtures and utilities


    - Implement test_project fixture
    - Create test_api_key fixture
    - Add mock_storage fixture
    - Create mock_llm_service fixture
    - _Requirements: 13.2_
  
  - [x] 13.2 Write unit tests for core services


    - Test API key generation and validation
    - Test storage backend implementations
    - Test conversation service
    - Test generation service
    - _Requirements: 13.3_
  
  - [x] 13.3 Write integration tests for API endpoints




    - Test project CRUD operations
    - Test document upload and processing
    - Test chat API endpoint
    - Test webhook endpoints
    - _Requirements: 13.4_
  
  - [ ]* 13.4 Write end-to-end tests
    - Test complete document upload → process → search flow
    - Test multi-turn conversation flow
    - Test platform webhook → response flow
    - _Requirements: 13.5_
  
  - [ ]* 13.5 Add test coverage reporting
    - Configure pytest-cov
    - Set coverage thresholds
    - Generate HTML coverage reports
    - _Requirements: 13.5_

- [-] 14. Migration utilities and scripts




  - [x] 14.1 Create migration script from Qelas AI


    - Rename database and tables
    - Create default project
    - Migrate existing documents to default project
    - Generate API keys for default project
    - _Requirements: 12.3, 12.5_
  
  - [x] 14.2 Create database seeding script


    - Seed sample projects
    - Create sample API keys
    - Upload sample documents
    - Generate sample conversations
    - _Requirements: 13.2_
  
  - [x] 14.3 Create configuration validation script


    - Validate all required environment variables
    - Check service connectivity
    - Verify API keys and credentials
    - Generate configuration report
    - _Requirements: 6.3_

- [x] 15. Health checks and monitoring




  - [x] 15.1 Update health check endpoint


    - Add project count to health response
    - Include conversation statistics
    - Add LLM service health check
    - Include platform adapter status
    - _Requirements: 11.1, 11.2, 11.3_
  
  - [x] 15.2 Add detailed service health checks

    - GET /api/v1/health/database
    - GET /api/v1/health/storage
    - GET /api/v1/health/llm
    - GET /api/v1/health/celery
    - _Requirements: 11.5_
  
  - [x] 15.3 Implement system metrics endpoint


    - GET /api/v1/metrics
    - Include database pool status
    - Add Celery queue length
    - Include storage usage
    - _Requirements: 11.4_
-

- [x] 16. Rate limiting and security




  - [x] 16.1 Configure rate limiting for endpoints


    - Apply limits to chat endpoints
    - Set limits for document upload
    - Configure webhook rate limits
    - _Requirements: 15.1, 15.2_
  
  - [x] 16.2 Add security headers middleware


    - Implement CSP, HSTS, X-Frame-Options
    - Configure CORS properly
    - Add request ID tracking
    - _Requirements: 15.3, 15.4_
  
  - [x] 16.3 Implement rate limit logging


    - Log rate limit violations
    - Track per-API-key usage
    - Generate usage reports
    - _Requirements: 15.5_
  
  - [x] 16.4 Add per-project rate limit overrides


    - Support custom rate limits in project config
    - Allow API key-level overrides
    - Document rate limit configuration
    - _Requirements: 15.6_

- [x] 17. Docker and deployment configuration




  - [x] 17.1 Update Docker Compose for template


    - Rename services with generic names
    - Add storage backend profiles
    - Configure environment variable templates
    - _Requirements: 7.1, 7.2_
  
  - [x] 17.2 Create production Docker Compose


    - Remove development-only services
    - Add production optimizations
    - Configure resource limits
    - _Requirements: 7.5_
  
  - [x] 17.3 Update Makefile with new commands


    - Add project management commands
    - Include API key generation commands
    - Add conversation management commands
    - _Requirements: 7.3_
  
  - [x] 17.4 Create Kubernetes deployment manifests


    - Create deployment YAMLs
    - Add service definitions
    - Configure ConfigMaps and Secrets
    - _Requirements: 7.4_

- [x] 18. Final cleanup and polish





  - [x] 18.1 Remove Qelas AI-specific code


    - Remove business-specific endpoints
    - Clean up unused models
    - Remove hardcoded values
    - _Requirements: 12.3_
  
  - [x] 18.2 Standardize error messages


    - Use generic error messages
    - Remove company-specific references
    - Improve error clarity
    - _Requirements: 12.4_
  
  - [x] 18.3 Update OpenAPI documentation


    - Rewrite descriptions for template
    - Add comprehensive examples
    - Document all authentication methods
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_
  
  - [x] 18.4 Create example applications


    - Simple web chat interface
    - Telegram bot example
    - WhatsApp bot example
    - CLI client example
    - _Requirements: 9.4_
  
  - [x] 18.5 Final testing and validation


    - Run full test suite
    - Test all deployment scenarios
    - Validate documentation accuracy
    - Perform security audit
    - _Requirements: 13.1, 13.6_

## Notes

- Tasks are designed to be executed sequentially within each major section
- Some tasks can be parallelized (e.g., different platform adapters)
- Testing tasks marked with * are optional but recommended
- Each task includes requirement references for traceability
- Migration from existing Qelas AI codebase should be done incrementally
- All changes should maintain backward compatibility where possible
- Documentation should be updated alongside code changes
