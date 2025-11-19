# Requirements Document - RAG Factory Template

## Introduction

Transform the existing Qelas AI RAG application into a general-purpose, modular, and reusable RAG Factory Template. This template will serve as a production-ready boilerplate for building document-based RAG (Retrieval-Augmented Generation) applications with minimal customization required.

The template provides a complete tech stack including Python FastAPI backend, PostgreSQL with pgvector for vector search, S3-compatible storage (switchable between MinIO for development and cloud S3 for production), Celery for background processing, and OpenAPI/Swagger documentation.

## Glossary

- **RAG Factory Template**: A modular, reusable boilerplate application for building RAG systems
- **System**: The RAG Factory Template application
- **Developer**: A software developer who uses the template to build a specific RAG application
- **End User**: A person who uses an application built from the template
- **API Key**: A unique identifier used to authenticate API requests
- **Project**: An isolated workspace within the system with its own API keys and documents
- **Document Pipeline**: The background process that extracts, chunks, embeds, and indexes documents
- **Vector Database**: PostgreSQL with pgvector extension for storing and searching embeddings
- **Storage Backend**: S3-compatible object storage (MinIO or cloud S3)
- **Configuration Profile**: A set of environment variables that define system behavior
- **Template Customization**: The process of adapting the template for a specific use case

## Requirements

### Requirement 1: Modular Architecture and Template Structure

**User Story:** As a Developer, I want a well-organized modular template structure, so that I can easily understand, customize, and extend the codebase for my specific RAG application.

#### Acceptance Criteria

1. THE System SHALL organize code into clear layers: core (infrastructure), services (business logic), api (endpoints), models (data), and workers (background tasks)

2. THE System SHALL provide abstract base classes and interfaces for all major components (authentication, storage, embeddings, chunking, retrieval)

3. THE System SHALL separate generic template code from customizable business logic through clearly marked extension points

4. THE System SHALL include comprehensive inline documentation explaining which files are meant to be customized versus which should remain unchanged

5. THE System SHALL provide a project structure that supports multiple deployment configurations (development, staging, production)

### Requirement 2: API Key Authentication System

**User Story:** As a Developer, I want a simple API key-based authentication system, so that End Users can securely access the RAG API without complex user management.

#### Acceptance Criteria

1. THE System SHALL implement API key authentication as the primary authentication mechanism

2. WHEN an API request is received, THE System SHALL validate the API key from the `X-API-Key` header or `Authorization: Bearer <key>` header

3. THE System SHALL support project-based API key isolation WHERE each project has its own set of API keys

4. THE System SHALL provide API endpoints for generating, listing, revoking, and rotating API keys

5. THE System SHALL store API keys securely using one-way hashing (bcrypt or similar)

6. THE System SHALL support optional API key expiration dates and usage limits

7. THE System SHALL include a development mode WHERE authentication can be completely disabled via environment variable

### Requirement 3: Flexible Storage Backend Configuration

**User Story:** As a Developer, I want to easily switch between MinIO (for local development) and cloud S3 storage (for staging/production), so that I can develop locally and deploy to production without code changes.

#### Acceptance Criteria

1. THE System SHALL support S3-compatible storage through a unified storage service interface

2. THE System SHALL allow switching between MinIO and cloud S3 providers (AWS S3, IDCloudHost, DigitalOcean Spaces, etc.) via environment variables

3. WHEN `STORAGE_BACKEND=minio` is configured, THE System SHALL connect to local MinIO instance

4. WHEN `STORAGE_BACKEND=s3` is configured, THE System SHALL connect to cloud S3 endpoint specified in configuration

5. THE System SHALL provide Docker Compose profiles for enabling/disabling MinIO container based on storage backend choice

6. THE System SHALL validate storage connectivity during application startup and report configuration errors clearly

### Requirement 4: Configurable Document Processing Pipeline

**User Story:** As a Developer, I want a flexible document processing pipeline with configurable chunking and embedding strategies, so that I can optimize the RAG system for my specific document types and use cases.

#### Acceptance Criteria

1. THE System SHALL support multiple document formats through pluggable extractor services (PDF, DOCX, TXT, Markdown)

2. THE System SHALL provide multiple chunking strategies (semantic, fixed-token, recursive, sentence-based) selectable via configuration

3. THE System SHALL support multiple embedding models (sentence-transformers, OpenAI, custom) through a unified embedding service interface

4. THE System SHALL allow per-project configuration of chunk size, overlap, and embedding model

5. THE System SHALL process documents asynchronously using Celery with configurable queue priorities

6. THE System SHALL track processing status and provide detailed progress information through API endpoints

### Requirement 5: Database Broker for Celery (No Redis Dependency)

**User Story:** As a Developer, I want Celery to use PostgreSQL as the message broker, so that I can reduce infrastructure complexity by eliminating Redis dependency.

#### Acceptance Criteria

1. THE System SHALL configure Celery to use PostgreSQL as both message broker and result backend

2. THE System SHALL NOT require Redis for any functionality in the default configuration

3. THE System SHALL provide clear documentation on optional Redis integration for developers who prefer it

4. THE System SHALL ensure Celery tasks execute reliably using database-backed queuing

5. THE System SHALL include database migrations for Celery metadata tables

### Requirement 6: Environment-Based Configuration System

**User Story:** As a Developer, I want all system behavior controlled through environment variables, so that I can deploy the same codebase to different environments without code modifications.

#### Acceptance Criteria

1. THE System SHALL load all configuration from environment variables using Pydantic Settings

2. THE System SHALL provide a comprehensive `.env.example` file documenting all available configuration options

3. THE System SHALL validate configuration on startup and fail fast with clear error messages for invalid settings

4. THE System SHALL support configuration profiles (development, staging, production) through environment variable presets

5. THE System SHALL allow overriding default values for all configurable parameters (database pool size, chunk size, rate limits, etc.)

6. THE System SHALL provide sensible defaults for all optional configuration values

### Requirement 7: Docker Containerization with Development Workflow

**User Story:** As a Developer, I want a complete Docker-based development environment, so that I can start developing immediately without manual service installation.

#### Acceptance Criteria

1. THE System SHALL provide Docker Compose configuration for all required services (PostgreSQL, backend, Celery worker)

2. THE System SHALL provide optional Docker Compose profiles for MinIO (development) and other optional services

3. THE System SHALL include a Makefile with common development commands (start, stop, logs, shell access, database operations)

4. THE System SHALL support hot-reload for backend code changes in development mode

5. THE System SHALL include health checks for all containerized services

6. THE System SHALL provide clear documentation for Docker-based development workflow

### Requirement 8: OpenAPI Documentation and API Contract

**User Story:** As a Developer, I want comprehensive OpenAPI/Swagger documentation, so that I can understand and test all API endpoints without reading source code.

#### Acceptance Criteria

1. THE System SHALL generate OpenAPI 3.0 specification automatically from FastAPI route definitions

2. THE System SHALL provide interactive Swagger UI at `/docs` endpoint

3. THE System SHALL provide ReDoc documentation at `/redoc` endpoint

4. THE System SHALL include detailed descriptions, request/response schemas, and examples for all endpoints

5. THE System SHALL document authentication requirements (API key) in OpenAPI specification

6. THE System SHALL organize endpoints into logical groups using OpenAPI tags

### Requirement 9: Template Customization Guide and Documentation

**User Story:** As a Developer, I want clear documentation on how to customize the template for my specific use case, so that I can quickly build my RAG application without trial and error.

#### Acceptance Criteria

1. THE System SHALL include a comprehensive README with quick start guide and architecture overview

2. THE System SHALL provide a CUSTOMIZATION_GUIDE.md documenting common customization scenarios

3. THE System SHALL include code comments marking extension points and customization areas

4. THE System SHALL provide example implementations for common customizations (custom document types, custom embeddings, custom retrieval logic)

5. THE System SHALL document the deployment process for common platforms (Docker, Kubernetes, cloud providers)

6. THE System SHALL include troubleshooting guide for common issues

### Requirement 10: Multi-Project Support and Isolation

**User Story:** As a Developer, I want to support multiple isolated projects within a single deployment, so that I can serve multiple tenants or use cases from one instance.

#### Acceptance Criteria

1. THE System SHALL support creating multiple projects with isolated document collections

2. THE System SHALL ensure API keys are scoped to specific projects

3. THE System SHALL prevent cross-project data access through API key validation

4. THE System SHALL provide project-level configuration overrides (embedding model, chunk size)

5. THE System SHALL include project management API endpoints (create, list, update, delete projects)

### Requirement 11: Comprehensive Health Checks and Monitoring

**User Story:** As a Developer, I want detailed health check endpoints, so that I can monitor system status and diagnose issues in production.

#### Acceptance Criteria

1. THE System SHALL provide a comprehensive health check endpoint at `/api/v1/health`

2. THE System SHALL check connectivity to all external dependencies (database, storage, Celery broker)

3. THE System SHALL return detailed status for each service component

4. THE System SHALL include system metrics (database pool status, queue length, storage usage)

5. THE System SHALL provide individual health check endpoints for each service component

6. THE System SHALL respond to health checks within 5 seconds to avoid timeout issues

### Requirement 12: Generic Naming and Branding Removal

**User Story:** As a Developer, I want all Qelas AI-specific naming and branding removed, so that I can easily rebrand the template for my own application.

#### Acceptance Criteria

1. THE System SHALL use generic naming throughout the codebase (e.g., "RAG API" instead of "Qelas AI")

2. THE System SHALL provide configuration variables for application name, version, and branding

3. THE System SHALL remove all business-specific logic and endpoints not related to core RAG functionality

4. THE System SHALL use placeholder values for all branding elements (logo, company name, contact info)

5. THE System SHALL document how to customize branding through environment variables and configuration files

### Requirement 13: Testing Infrastructure and Examples

**User Story:** As a Developer, I want a complete testing infrastructure with examples, so that I can ensure my customizations don't break core functionality.

#### Acceptance Criteria

1. THE System SHALL include pytest configuration with async support

2. THE System SHALL provide test fixtures for common scenarios (mock documents, test API keys, test projects)

3. THE System SHALL include example unit tests for services layer

4. THE System SHALL include example integration tests for API endpoints

5. THE System SHALL provide test coverage reporting configuration

6. THE System SHALL document testing best practices and how to run tests

### Requirement 14: Database Migrations with Alembic

**User Story:** As a Developer, I want database schema managed through migrations, so that I can evolve the schema safely across environments.

#### Acceptance Criteria

1. THE System SHALL use Alembic for database migration management

2. THE System SHALL include initial migration creating all required tables

3. THE System SHALL provide clear documentation on creating and applying migrations

4. THE System SHALL include migration for pgvector extension setup

5. THE System SHALL support both upgrade and downgrade migration paths

### Requirement 15: Rate Limiting and Security Headers

**User Story:** As a Developer, I want built-in rate limiting and security headers, so that my deployed application is protected against common attacks.

#### Acceptance Criteria

1. THE System SHALL implement rate limiting using slowapi with configurable limits

2. THE System SHALL apply appropriate rate limits to different endpoint categories (auth, upload, query)

3. THE System SHALL include security headers middleware (CSP, HSTS, X-Frame-Options, etc.)

4. THE System SHALL provide CORS configuration through environment variables

5. THE System SHALL log rate limit violations for monitoring

6. THE System SHALL allow rate limit configuration per project or API key

### Requirement 16: AI-Powered Response Generation

**User Story:** As a Developer, I want AI-powered response generation using LLMs, so that End Users can get intelligent answers based on retrieved document context.

#### Acceptance Criteria

1. THE System SHALL provide an LLM service interface supporting multiple providers (Gemini, OpenAI, Anthropic)

2. THE System SHALL use Google Gemini as the default LLM provider

3. THE System SHALL allow LLM provider and model selection through environment variables

4. THE System SHALL implement a complete RAG generation pipeline that retrieves context, builds prompts, and generates responses

5. THE System SHALL support both streaming and non-streaming response generation

6. THE System SHALL provide customizable prompt templates for different use cases

7. THE System SHALL include retrieved document sources in generation responses for transparency

8. THE System SHALL handle LLM API errors gracefully with fallback responses

### Requirement 17: Conversation Context Management

**User Story:** As a Developer, I want conversation context management, so that End Users can have natural multi-turn conversations with context continuity.

#### Acceptance Criteria

1. THE System SHALL store conversation history in the database with user and assistant turns

2. THE System SHALL support multiple conversations per project with unique conversation IDs

3. THE System SHALL include recent conversation history (configurable limit) when generating responses

4. THE System SHALL associate conversations with specific platforms (Telegram, WhatsApp, API)

5. THE System SHALL provide API endpoints for retrieving, clearing, and managing conversation history

6. THE System SHALL automatically create conversations on first message from a platform user

7. THE System SHALL support conversation metadata for custom attributes

8. THE System SHALL provide conversation timeout and archival functionality

### Requirement 18: Messaging Platform Integration

**User Story:** As a Developer, I want ready-to-use integrations for Telegram and WhatsApp, so that I can quickly deploy conversational AI applications on popular messaging platforms.

#### Acceptance Criteria

1. THE System SHALL provide a platform adapter interface for messaging platform integrations

2. THE System SHALL include a Telegram Bot adapter with webhook support

3. THE System SHALL include a WhatsApp Business API adapter with webhook support

4. THE System SHALL provide a unified message handler that works across all platforms

5. THE System SHALL support platform-specific features (typing indicators, message formatting)

6. THE System SHALL handle webhook verification and security for each platform

7. THE System SHALL provide configuration for platform credentials through environment variables

8. THE System SHALL allow developers to add custom platform adapters by implementing the interface

### Requirement 19: Generic Chat API Endpoint

**User Story:** As a Developer, I want a generic chat API endpoint, so that I can integrate the RAG system with custom applications and platforms.

#### Acceptance Criteria

1. THE System SHALL provide a REST API endpoint for chat interactions

2. THE System SHALL support both synchronous and streaming response modes

3. THE System SHALL accept conversation ID for multi-turn conversations

4. THE System SHALL return generated response along with source documents and metadata

5. THE System SHALL support Server-Sent Events (SSE) for streaming responses

6. THE System SHALL validate API key authentication for chat endpoints

7. THE System SHALL apply rate limiting to chat endpoints

8. THE System SHALL provide OpenAPI documentation for chat endpoints

### Requirement 20: Multi-Agent System (Optional)

**User Story:** As a Developer, I want an optional multi-agent system with Frontliner and Expert agents, so that the system can handle greetings, clarify ambiguous questions, and provide better user experience.

#### Acceptance Criteria

1. THE System SHALL provide a two-tier agent architecture with Frontliner Agent and Expert Agent

2. THE System SHALL allow enabling or disabling multi-agent mode through environment configuration

3. WHEN multi-agent mode is enabled, THE System SHALL route all user messages through the Frontliner Agent first

4. THE Frontliner Agent SHALL handle simple greetings and small talk without calling the Expert Agent

5. THE Frontliner Agent SHALL detect ambiguous questions and request clarification from users before calling the Expert Agent

6. THE Frontliner Agent SHALL decide when to call the Expert Agent based on query complexity and knowledge requirements

7. THE Expert Agent SHALL perform RAG operations (retrieval and generation) when called by the Frontliner Agent

8. THE Expert Agent SHALL return structured responses with sources and metadata to the Frontliner Agent

9. THE Frontliner Agent SHALL format the Expert Agent's response with friendly tone before sending to users

10. THE System SHALL provide clear reasoning and metadata for agent decisions in response metadata

11. THE System SHALL support configuration of agent behavior (temperature, thresholds, max clarification attempts)

12. WHEN multi-agent mode is disabled, THE System SHALL use direct RAG mode with single Expert Agent
