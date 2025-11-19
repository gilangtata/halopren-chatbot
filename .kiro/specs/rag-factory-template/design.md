# Design Document - RAG Factory Template

## Overview

The RAG Factory Template is a production-ready, modular boilerplate for building document-based Retrieval-Augmented Generation (RAG) applications. It transforms the existing Qelas AI codebase into a general-purpose template that developers can quickly customize for their specific use cases.

### Design Goals

1. **Modularity**: Clear separation of concerns with pluggable components
2. **Simplicity**: API key authentication, minimal dependencies (no Redis)
3. **Flexibility**: Support multiple storage backends, embedding models, and chunking strategies
4. **Developer Experience**: Comprehensive documentation, Docker-based workflow, hot-reload
5. **Production Ready**: Security headers, rate limiting, health checks, monitoring

### Key Design Decisions

- **API Key over JWT**: Simpler for most RAG use cases, easier to integrate
- **PostgreSQL for Everything**: Database + vector store + Celery broker (eliminates Redis)
- **S3-Compatible Storage**: Unified interface supporting MinIO (dev) and cloud S3 (prod)
- **Environment-Driven Config**: Zero code changes between environments
- **Multi-Project Architecture**: Single deployment serves multiple isolated projects

## Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Client Applications                      │
│                    (Web, Mobile, CLI, Scripts)                   │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTP + API Key
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend (Port 8000)                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │ API Key Auth │  │ Rate Limiter │  │   Security   │          │
│  │  Middleware  │  │  Middleware  │  │   Headers    │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    API Endpoints (v1)                     │  │
│  │  • Projects  • Documents  • Search  • API Keys  • Health │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    Service Layer                          │  │
│  │  • Storage  • Embeddings  • Chunking  • Retrieval        │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                  Repository Layer                         │  │
│  │  • Projects  • Documents  • Chunks  • API Keys           │  │
│  └──────────────────────────────────────────────────────────┘  │
└───────────────┬─────────────────────────────┬──────────────────┘
                │                             │
                ▼                             ▼
┌───────────────────────────┐   ┌────────────────────────────────┐
│  PostgreSQL + pgvector    │   │   S3-Compatible Storage        │
│  • Application Data       │   │   • MinIO (Development)        │
│  • Vector Embeddings      │   │   • AWS S3 (Production)        │
│  • Celery Broker/Backend  │   │   • IDCloudHost / DO Spaces   │
└───────────────┬───────────┘   └────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Celery Worker (Background)                    │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │              Document Processing Pipeline                 │  │
│  │  1. Extract → 2. Chunk → 3. Embed → 4. Index            │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### Layer Responsibilities

**API Layer** (`app/api/v1/`)
- HTTP request/response handling
- Input validation (Pydantic schemas)
- Authentication enforcement
- Rate limiting
- OpenAPI documentation

**Service Layer** (`app/services/`)
- Business logic implementation
- Orchestration of multiple operations
- External service integration (LLMs, embeddings)
- Error handling and retries

**Repository Layer** (`app/repositories/`)
- Database access abstraction
- Query optimization
- Transaction management
- Data mapping (ORM ↔ Domain models)

**Worker Layer** (`app/workers/`)
- Asynchronous task execution
- Long-running operations
- Background job scheduling
- Progress tracking

## Components and Interfaces

### 1. Authentication System

#### API Key Model

```python
class APIKey(Base):
    __tablename__ = "api_keys"
    
    id: int                          # Primary key
    key_hash: str                    # bcrypt hash of API key
    key_prefix: str                  # First 8 chars for identification
    name: str                        # Human-readable name
    project_id: int                  # Foreign key to projects
    created_at: datetime
    expires_at: Optional[datetime]   # Optional expiration
    last_used_at: Optional[datetime]
    is_active: bool                  # Can be revoked
    rate_limit_override: Optional[int]  # Custom rate limit
```

#### Authentication Flow

```
1. Client sends request with header: X-API-Key: rag_abc123...xyz789
2. AuthMiddleware extracts key from header
3. Lookup key_prefix in database (fast index lookup)
4. Verify full key hash matches (bcrypt.verify)
5. Check expiration and is_active status
6. Load associated project into request.state
7. Update last_used_at timestamp (async)
8. Continue to endpoint handler
```

#### API Key Generation

```python
def generate_api_key() -> tuple[str, str, str]:
    """
    Generate a new API key.
    
    Returns:
        tuple: (full_key, key_hash, key_prefix)
        - full_key: "rag_" + 48 random chars (shown once)
        - key_hash: bcrypt hash for storage
        - key_prefix: first 8 chars for identification
    """
    prefix = "rag_"
    random_part = secrets.token_urlsafe(36)  # 48 chars base64
    full_key = prefix + random_part
    key_hash = bcrypt.hashpw(full_key.encode(), bcrypt.gensalt())
    key_prefix = full_key[:12]  # "rag_" + 8 chars
    return full_key, key_hash, key_prefix
```

### 2. Storage Service Interface

#### Abstract Storage Interface

```python
class StorageBackend(ABC):
    """Abstract interface for S3-compatible storage."""
    
    @abstractmethod
    async def upload_file(
        self, 
        file_path: str, 
        object_name: str,
        metadata: Optional[Dict[str, str]] = None
    ) -> str:
        """Upload file and return object URL."""
        pass
    
    @abstractmethod
    async def download_file(
        self, 
        object_name: str, 
        destination: str
    ) -> str:
        """Download file to local path."""
        pass
    
    @abstractmethod
    async def delete_file(self, object_name: str) -> bool:
        """Delete file from storage."""
        pass
    
    @abstractmethod
    async def get_presigned_url(
        self, 
        object_name: str, 
        expiry: int = 3600
    ) -> str:
        """Generate presigned URL for temporary access."""
        pass
    
    @abstractmethod
    async def check_health(self) -> bool:
        """Check storage backend connectivity."""
        pass
```

#### Implementation Strategy

```python
# app/services/storage/factory.py
def get_storage_backend() -> StorageBackend:
    """Factory function to get storage backend based on config."""
    backend_type = settings.storage_backend  # "minio" or "s3"
    
    if backend_type == "minio":
        return MinIOStorage(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            bucket=settings.minio_bucket,
            secure=settings.minio_secure
        )
    elif backend_type == "s3":
        return S3Storage(
            endpoint=settings.s3_endpoint,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            bucket=settings.s3_bucket,
            region=settings.s3_region,
            secure=settings.s3_secure
        )
    else:
        raise ValueError(f"Unknown storage backend: {backend_type}")
```

### 3. Project Management System

#### Project Model

```python
class Project(Base):
    __tablename__ = "projects"
    
    id: int
    name: str                        # Unique project name
    slug: str                        # URL-safe identifier
    description: Optional[str]
    created_at: datetime
    updated_at: datetime
    is_active: bool
    
    # Configuration overrides (JSON)
    config: Dict[str, Any] = {
        "chunk_size": 750,
        "chunk_overlap": 75,
        "chunking_strategy": "semantic",
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "max_documents": None,        # Optional limit
        "allowed_file_types": ["pdf", "txt", "docx"]
    }
    
    # Relationships
    api_keys: List[APIKey]
    documents: List[Document]
```

#### Project Isolation

- All documents belong to a project
- All chunks belong to a document (which belongs to a project)
- API keys are scoped to a project
- Search queries are automatically filtered by project
- No cross-project data leakage

### 4. Document Processing Pipeline

#### Pipeline Stages

```python
# Stage 1: Upload & Store
POST /api/v1/projects/{project_id}/documents/upload
→ Store file in S3
→ Create Document record (status=PENDING)
→ Trigger processing pipeline

# Stage 2: Extract (Celery Task)
extract_document_task(document_id)
→ Download from S3
→ Extract text (PDF/DOCX/TXT)
→ Store extracted text
→ Update status=EXTRACTING → EXTRACTED

# Stage 3: Chunk (Celery Task)
chunk_document_task(document_id)
→ Load extracted text
→ Apply chunking strategy
→ Create DocumentChunk records
→ Update status=CHUNKING → CHUNKED

# Stage 4: Embed (Celery Task)
embed_chunks_task(document_id)
→ Load chunks
→ Generate embeddings (batch)
→ Update chunk embeddings
→ Update status=EMBEDDING → COMPLETED

# Stage 5: Index (Automatic)
→ pgvector automatically indexes embeddings
→ Ready for similarity search
```

#### Celery Task Chain

```python
from celery import chain

def process_document_pipeline(document_id: int, project_id: int):
    """Orchestrate document processing pipeline."""
    workflow = chain(
        extract_document_task.s(document_id),
        chunk_document_task.s(document_id),
        embed_chunks_task.s(document_id),
        finalize_document_task.s(document_id)
    )
    return workflow.apply_async(queue='default')
```

### 5. Embedding Service Interface

#### Abstract Embedding Interface

```python
class EmbeddingService(ABC):
    """Abstract interface for embedding generation."""
    
    @abstractmethod
    async def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for single text."""
        pass
    
    @abstractmethod
    async def generate_embeddings_batch(
        self, 
        texts: List[str]
    ) -> List[List[float]]:
        """Generate embeddings for multiple texts (optimized)."""
        pass
    
    @abstractmethod
    def get_dimensions(self) -> int:
        """Return embedding vector dimensions."""
        pass
    
    @abstractmethod
    async def check_health(self) -> bool:
        """Check embedding service availability."""
        pass
```

#### Supported Implementations

1. **SentenceTransformersEmbedding** (Default)
   - Local model, no API calls
   - Models: all-MiniLM-L6-v2 (384d), all-mpnet-base-v2 (768d)
   - Fast, free, offline capable

2. **OpenAIEmbedding** (Optional)
   - API-based: text-embedding-3-small (1536d)
   - Requires API key
   - High quality, cost per request

3. **CustomEmbedding** (Extension Point)
   - Developers can implement custom embedding logic
   - Must follow EmbeddingService interface

### 6. Retrieval and Search

#### Hybrid Search Strategy

```python
class HybridSearchService:
    """Combines vector similarity + keyword search."""
    
    async def search(
        self,
        query: str,
        project_id: int,
        top_k: int = 10,
        min_similarity: float = 0.7,
        filters: Optional[Dict] = None
    ) -> List[SearchResult]:
        """
        Hybrid search combining:
        1. Vector similarity (pgvector cosine distance)
        2. Keyword matching (PostgreSQL full-text search)
        3. BM25 ranking (optional)
        
        Results are merged and re-ranked.
        """
        # Generate query embedding
        query_embedding = await self.embedding_service.generate_embedding(query)
        
        # Vector search
        vector_results = await self.vector_search(
            query_embedding, 
            project_id, 
            top_k * 2
        )
        
        # Keyword search
        keyword_results = await self.keyword_search(
            query, 
            project_id, 
            top_k * 2
        )
        
        # Merge and re-rank
        merged = self.merge_results(vector_results, keyword_results)
        
        # Apply filters
        if filters:
            merged = self.apply_filters(merged, filters)
        
        return merged[:top_k]
```

## Data Models

### Core Database Schema

```sql
-- Projects table
CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    slug VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    config JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- API Keys table
CREATE TABLE api_keys (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    key_hash VARCHAR(255) NOT NULL,
    key_prefix VARCHAR(12) NOT NULL,
    name VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP,
    last_used_at TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    rate_limit_override INTEGER,
    created_at TIMESTAMP DEFAULT NOW(),
    INDEX idx_key_prefix (key_prefix),
    INDEX idx_project_active (project_id, is_active)
);

-- Documents table
CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    filename VARCHAR(255) NOT NULL,
    file_size BIGINT,
    file_type VARCHAR(50),
    storage_path VARCHAR(500) NOT NULL,
    status VARCHAR(50) DEFAULT 'PENDING',
    extracted_text TEXT,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    INDEX idx_project_status (project_id, status)
);

-- Document Chunks table
CREATE TABLE document_chunks (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER,
    embedding VECTOR(384),  -- Dimension depends on model
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    INDEX idx_document (document_id),
    INDEX idx_project (project_id)
);

-- Vector similarity index (IVFFlat for large datasets)
CREATE INDEX idx_chunks_embedding ON document_chunks 
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

-- Processing Jobs table (Celery task tracking)
CREATE TABLE processing_jobs (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    task_id VARCHAR(255) UNIQUE,
    task_type VARCHAR(100),
    status VARCHAR(50) DEFAULT 'PENDING',
    progress_percent FLOAT DEFAULT 0.0,
    error_message TEXT,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);
```

## Error Handling

### Error Hierarchy

```python
class RAGFactoryException(Exception):
    """Base exception for all template errors."""
    def __init__(self, message: str, error_code: str, status_code: int = 500):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code

class AuthenticationError(RAGFactoryException):
    """API key authentication failed."""
    def __init__(self, message: str = "Invalid API key"):
        super().__init__(message, "AUTH_ERROR", 401)

class ProjectNotFoundError(RAGFactoryException):
    """Project does not exist."""
    def __init__(self, project_id: int):
        super().__init__(
            f"Project {project_id} not found", 
            "PROJECT_NOT_FOUND", 
            404
        )

class StorageError(RAGFactoryException):
    """Storage backend operation failed."""
    def __init__(self, message: str):
        super().__init__(message, "STORAGE_ERROR", 500)

class ProcessingError(RAGFactoryException):
    """Document processing failed."""
    def __init__(self, message: str):
        super().__init__(message, "PROCESSING_ERROR", 500)
```

### Error Response Format

```json
{
    "error": "AUTH_ERROR",
    "message": "Invalid API key",
    "details": {
        "key_prefix": "rag_abc12345",
        "reason": "Key not found or expired"
    },
    "request_id": "req_xyz789",
    "timestamp": "2025-11-12T10:30:00Z"
}
```

## Testing Strategy

### Test Pyramid

```
                    ┌─────────────┐
                    │   E2E Tests │  (Few)
                    │  Full flows │
                    └─────────────┘
                  ┌───────────────────┐
                  │ Integration Tests │  (Some)
                  │  API + Database   │
                  └───────────────────┘
              ┌─────────────────────────────┐
              │      Unit Tests             │  (Many)
              │  Services, Repositories     │
              └─────────────────────────────┘
```

### Test Categories

**Unit Tests** (`tests/unit/`)
- Service layer logic
- Repository queries
- Utility functions
- No external dependencies (mocked)

**Integration Tests** (`tests/integration/`)
- API endpoints with test database
- Storage operations with test bucket
- Celery tasks with test broker

**E2E Tests** (`tests/e2e/`)
- Complete document upload → process → search flow
- Multi-project isolation
- API key lifecycle

### Test Fixtures

```python
@pytest.fixture
async def test_project(db_session):
    """Create a test project."""
    project = Project(
        name="Test Project",
        slug="test-project",
        config={"chunk_size": 500}
    )
    db_session.add(project)
    await db_session.commit()
    return project

@pytest.fixture
async def test_api_key(db_session, test_project):
    """Create a test API key."""
    full_key, key_hash, key_prefix = generate_api_key()
    api_key = APIKey(
        project_id=test_project.id,
        key_hash=key_hash,
        key_prefix=key_prefix,
        name="Test Key"
    )
    db_session.add(api_key)
    await db_session.commit()
    return full_key, api_key

@pytest.fixture
def mock_storage():
    """Mock storage backend for testing."""
    storage = Mock(spec=StorageBackend)
    storage.upload_file.return_value = "s3://bucket/test.pdf"
    storage.check_health.return_value = True
    return storage
```

## Configuration Management

### Environment Variables Structure

```bash
# ============================================================================
# Application Configuration
# ============================================================================
APP_NAME="RAG API"
APP_VERSION="1.0.0"
DEBUG=false
LOG_LEVEL=INFO

# ============================================================================
# Database Configuration
# ============================================================================
POSTGRES_SERVER=postgres
POSTGRES_PORT=5432
POSTGRES_USER=raguser
POSTGRES_PASSWORD=changeme
POSTGRES_DB=rag_factory
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20

# ============================================================================
# Storage Configuration
# ============================================================================
STORAGE_BACKEND=minio  # or "s3"

# MinIO (Development)
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin123
MINIO_BUCKET=documents
MINIO_SECURE=false

# Cloud S3 (Production)
S3_ENDPOINT=s3.amazonaws.com  # or is3.cloudhost.id
S3_ACCESS_KEY=your_access_key
S3_SECRET_KEY=your_secret_key
S3_BUCKET=rag-documents
S3_REGION=us-east-1
S3_SECURE=true

# ============================================================================
# Celery Configuration (Database-backed)
# ============================================================================
CELERY_BROKER_URL=sqla+postgresql://raguser:changeme@postgres:5432/rag_factory
CELERY_RESULT_BACKEND=db+postgresql://raguser:changeme@postgres:5432/rag_factory

# ============================================================================
# Embedding Configuration
# ============================================================================
EMBEDDING_PROVIDER=sentence-transformers  # or "openai"
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
VECTOR_DIMENSIONS=384

# OpenAI (if using OpenAI embeddings)
OPENAI_API_KEY=sk-...

# ============================================================================
# Document Processing Configuration
# ============================================================================
DEFAULT_CHUNK_SIZE=750
DEFAULT_CHUNK_OVERLAP=75
DEFAULT_CHUNKING_STRATEGY=semantic
MAX_FILE_SIZE_MB=50
ALLOWED_FILE_TYPES=pdf,txt,docx,md

# ============================================================================
# Security Configuration
# ============================================================================
API_KEY_PREFIX=rag_
API_KEY_LENGTH=48
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# ============================================================================
# Rate Limiting Configuration
# ============================================================================
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PER_MINUTE=60
RATE_LIMIT_UPLOAD_PER_HOUR=10
RATE_LIMIT_SEARCH_PER_MINUTE=20
```

### Configuration Profiles

**Development** (`.env.development`)
- DEBUG=true
- STORAGE_BACKEND=minio
- Relaxed rate limits
- Verbose logging

**Staging** (`.env.staging`)
- DEBUG=false
- STORAGE_BACKEND=s3
- Production-like settings
- Moderate rate limits

**Production** (`.env.production`)
- DEBUG=false
- STORAGE_BACKEND=s3
- Strict rate limits
- Error-level logging only
- All secrets from environment/secrets manager

## Deployment Architecture

### Docker Compose Structure

```yaml
services:
  # Always required
  postgres:
    image: pgvector/pgvector:pg16
    # ... configuration
  
  backend:
    build: ./backend
    depends_on: [postgres]
    # ... configuration
  
  celery-worker:
    build: ./backend
    command: celery -A app.celery_app worker
    depends_on: [postgres]
    # ... configuration
  
  # Optional (development only)
  minio:
    image: minio/minio:latest
    profiles: [development]
    # ... configuration
```

### Kubernetes Deployment (Optional)

```yaml
# Deployment structure for production
- Deployment: backend (3 replicas)
- Deployment: celery-worker (2 replicas)
- StatefulSet: postgres (1 replica + backup)
- Service: backend (LoadBalancer)
- Service: postgres (ClusterIP)
- ConfigMap: app-config
- Secret: app-secrets
- PersistentVolumeClaim: postgres-data
```

## Migration from Qelas AI

### Changes Required

1. **Rename all occurrences**
   - "Qelas AI" → "RAG API" (configurable)
   - "qelas-ai" → "rag-factory"
   - Database name, container names, etc.

2. **Remove business-specific code**
   - Remove Qelas-specific endpoints
   - Remove custom business logic
   - Keep only core RAG functionality

3. **Replace JWT with API Key**
   - Remove user registration/login endpoints
   - Remove JWT token generation
   - Implement API key middleware
   - Add API key management endpoints

4. **Add project management**
   - Create projects table
   - Add project_id to all relevant tables
   - Implement project isolation
   - Add project CRUD endpoints

5. **Generalize configuration**
   - Extract hardcoded values to environment variables
   - Make all settings configurable
   - Provide sensible defaults

6. **Update documentation**
   - Rewrite README for template usage
   - Add CUSTOMIZATION_GUIDE.md
   - Update API documentation
   - Add deployment guides

### Migration Script

```python
# scripts/migrate_to_template.py
"""
Script to migrate Qelas AI to RAG Factory Template.

Usage: python scripts/migrate_to_template.py
"""

def migrate():
    # 1. Rename database
    # 2. Add projects table
    # 3. Create default project
    # 4. Migrate existing documents to default project
    # 5. Generate API keys for default project
    # 6. Update configuration files
    pass
```

## Security Considerations

### API Key Security

- Keys stored as bcrypt hashes (never plaintext)
- Keys shown only once at generation
- Support key rotation without downtime
- Optional expiration dates
- Rate limiting per key
- Audit logging of key usage

### Data Isolation

- Project-level isolation enforced at database level
- API keys scoped to single project
- No cross-project queries possible
- Soft deletes for audit trail

### Storage Security

- Presigned URLs for temporary access
- Bucket policies restrict access
- Encryption at rest (S3 server-side)
- Encryption in transit (HTTPS)

### Input Validation

- File type validation
- File size limits
- Content scanning (optional)
- SQL injection prevention (parameterized queries)
- XSS prevention (output encoding)

## Performance Optimization

### Database Optimization

- Connection pooling (10-20 connections)
- Prepared statements
- Batch inserts for chunks
- Efficient vector indexing (IVFFlat)
- Query result caching (optional)

### Embedding Optimization

- Batch processing (32 texts per batch)
- Model caching (singleton)
- GPU acceleration (if available)
- Async generation

### Storage Optimization

- Multipart uploads for large files
- Presigned URLs for direct access
- CDN integration (optional)
- Compression for text files

### Celery Optimization

- Task prioritization (queues)
- Task result expiration
- Worker autoscaling
- Task retries with exponential backoff

## Monitoring and Observability

### Health Checks

```python
GET /api/v1/health
{
    "status": "healthy",
    "version": "1.0.0",
    "services": {
        "database": {
            "status": "connected",
            "pool_size": 10,
            "active_connections": 3
        },
        "storage": {
            "status": "connected",
            "backend": "minio"
        },
        "celery": {
            "status": "running",
            "active_tasks": 2,
            "queue_length": 5
        }
    },
    "timestamp": "2025-11-12T10:30:00Z"
}
```

### Metrics (Optional Integration)

- Request rate and latency
- Error rates by endpoint
- Document processing throughput
- Storage usage
- Database query performance
- Celery task metrics

### Logging

- Structured JSON logging
- Request ID tracing
- Error stack traces
- Audit logs for sensitive operations
- Log levels: DEBUG, INFO, WARNING, ERROR, CRITICAL

## AI Generation Module

### Overview

The generation module provides AI-powered response generation using retrieved context from the RAG system. This is the core feature for building conversational applications like customer service bots, consultants, and expert advisors.

The system supports two operational modes:
1. **Direct Mode**: Single LLM directly generates RAG responses (simple, fast)
2. **Multi-Agent Mode**: Two-tier agent system with Frontliner and Expert agents (intelligent, better UX)

## Multi-Agent Architecture (Optional)

### Agent System Overview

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

### Frontliner Agent

#### Responsibilities

1. **Greeting Handler**: Respond to hi, hello, thanks, bye
2. **Intent Classifier**: Determine if question needs Expert
3. **Ambiguity Detector**: Identify unclear questions
4. **Clarification Manager**: Ask follow-up questions
5. **Response Formatter**: Polish Expert's answer for user
6. **Conversation Router**: Decide agent workflow

#### Implementation

```python
class FrontlinerAgent:
    """
    First-line agent that handles user interaction and orchestration.
    
    Responsibilities:
    - Handle greetings and small talk
    - Detect ambiguous questions
    - Route to Expert Agent when needed
    - Format final responses
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        expert_agent: Optional['ExpertAgent'] = None
    ):
        self.llm = llm_service
        self.expert = expert_agent
        self.system_prompt = self._build_system_prompt()
    
    def _build_system_prompt(self) -> str:
        """Build Frontliner's system prompt."""
        return """You are a friendly frontliner assistant. Your role:

1. GREETINGS: Respond warmly to greetings (hi, hello, thanks, bye)
   - Keep it brief and friendly
   - Don't call Expert for simple greetings

2. SMALL TALK: Handle casual conversation
   - Be polite and helpful
   - Redirect to main purpose if needed

3. AMBIGUITY DETECTION: Identify unclear questions
   - Check if question has multiple interpretations
   - Ask clarifying questions if ambiguous
   - Examples of ambiguity:
     * "How do I reset?" → Reset what? Password? Settings? Device?
     * "It's not working" → What's not working? What error?
     * "Tell me about pricing" → Which product? Which plan?

4. EXPERT ROUTING: Decide when to call Expert Agent
   - Call Expert for knowledge-based questions
   - Provide clear context to Expert
   - Format Expert's response for user

5. RESPONSE FORMAT: Always respond in JSON:
   {
     "action": "respond" | "clarify" | "call_expert",
     "message": "Your response to user",
     "clarification_needed": "What needs clarification",
     "expert_query": "Clarified query for Expert",
     "reasoning": "Why you chose this action"
   }

Be concise, friendly, and helpful."""
    
    async def process_message(
        self,
        user_message: str,
        conversation_history: List[Dict],
        project_id: int
    ) -> AgentResponse:
        """
        Process user message and decide action.
        
        Returns:
            AgentResponse with action and message
        """
        
        # Build prompt with conversation context
        prompt = self._build_prompt(user_message, conversation_history)
        
        # Get Frontliner's decision
        result = await self.llm.generate_response(
            prompt=prompt,
            temperature=0.3,  # Lower temperature for consistent routing
            max_tokens=500
        )
        
        # Parse JSON response
        try:
            decision = json.loads(result.text)
        except json.JSONDecodeError:
            # Fallback if LLM doesn't return valid JSON
            decision = {
                "action": "respond",
                "message": result.text,
                "reasoning": "Fallback response"
            }
        
        # Execute action based on decision
        if decision["action"] == "respond":
            # Direct response (greeting, small talk)
            return AgentResponse(
                agent="frontliner",
                action="respond",
                message=decision["message"],
                metadata={"reasoning": decision.get("reasoning")}
            )
        
        elif decision["action"] == "clarify":
            # Need clarification
            return AgentResponse(
                agent="frontliner",
                action="clarify",
                message=decision["message"],
                metadata={
                    "clarification_needed": decision.get("clarification_needed"),
                    "reasoning": decision.get("reasoning")
                }
            )
        
        elif decision["action"] == "call_expert":
            # Route to Expert Agent
            if not self.expert:
                # Fallback if Expert not available
                return AgentResponse(
                    agent="frontliner",
                    action="respond",
                    message="I'll help you with that. Let me search for information...",
                    metadata={"expert_unavailable": True}
                )
            
            # Call Expert Agent
            expert_query = decision.get("expert_query", user_message)
            expert_response = await self.expert.process_query(
                query=expert_query,
                conversation_history=conversation_history,
                project_id=project_id
            )
            
            # Format Expert's response
            final_message = await self._format_expert_response(
                expert_response=expert_response,
                original_query=user_message
            )
            
            return AgentResponse(
                agent="frontliner",
                action="respond",
                message=final_message,
                metadata={
                    "expert_called": True,
                    "expert_query": expert_query,
                    "sources": expert_response.sources,
                    "reasoning": decision.get("reasoning")
                }
            )
        
        else:
            # Unknown action, fallback
            return AgentResponse(
                agent="frontliner",
                action="respond",
                message="I'm here to help! Could you please rephrase your question?",
                metadata={"unknown_action": decision.get("action")}
            )
    
    async def _format_expert_response(
        self,
        expert_response: AgentResponse,
        original_query: str
    ) -> str:
        """Format Expert's response with friendly tone."""
        
        prompt = f"""Format this expert answer for the user in a friendly way.

Original Question: {original_query}

Expert Answer: {expert_response.message}

Instructions:
- Keep the factual information intact
- Add a friendly opening if appropriate
- Make it conversational but professional
- Keep it concise
- Don't add information not in the expert answer

Formatted Response:"""
        
        result = await self.llm.generate_response(
            prompt=prompt,
            temperature=0.7,
            max_tokens=800
        )
        
        return result.text
    
    def _build_prompt(
        self,
        user_message: str,
        conversation_history: List[Dict]
    ) -> str:
        """Build prompt with conversation context."""
        
        history_text = ""
        if conversation_history:
            history_text = "\n".join([
                f"{turn['role'].title()}: {turn['content']}"
                for turn in conversation_history[-5:]  # Last 5 turns
            ])
        
        return f"""{self.system_prompt}

Conversation History:
{history_text or "No previous conversation"}

User Message: {user_message}

Analyze the message and decide the appropriate action. Respond in JSON format."""


class ExpertAgent:
    """
    Expert agent that performs RAG and generates knowledge-based answers.
    
    Responsibilities:
    - Receive clarified queries from Frontliner
    - Perform vector search
    - Generate accurate answers with sources
    - Return structured response
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        retrieval_service: RetrievalService,
        embedding_service: EmbeddingService
    ):
        self.llm = llm_service
        self.retrieval = retrieval_service
        self.embedding = embedding_service
        self.system_prompt = self._build_system_prompt()
    
    def _build_system_prompt(self) -> str:
        """Build Expert's system prompt."""
        return """You are an expert knowledge assistant. Your role:

1. ACCURACY: Provide accurate answers based ONLY on the context provided
   - Don't make up information
   - If context doesn't contain the answer, say so clearly

2. CITATIONS: Reference sources when answering
   - Mention which document/section the information comes from
   - Be specific about sources

3. COMPLETENESS: Provide comprehensive answers
   - Cover all relevant aspects
   - Include steps, examples, or details as needed

4. CLARITY: Explain clearly and concisely
   - Use bullet points or numbered lists when appropriate
   - Break down complex information

5. HONESTY: Acknowledge limitations
   - If information is partial, say so
   - If context is insufficient, explain what's missing

Format your response clearly and professionally."""
    
    async def process_query(
        self,
        query: str,
        conversation_history: List[Dict],
        project_id: int
    ) -> AgentResponse:
        """
        Process query using RAG pipeline.
        
        Args:
            query: Clarified query from Frontliner
            conversation_history: Recent conversation context
            project_id: Project for document retrieval
        
        Returns:
            AgentResponse with answer and sources
        """
        
        # Step 1: Retrieve relevant context
        search_results = await self.retrieval.search(
            query=query,
            project_id=project_id,
            top_k=5,
            min_similarity=0.7
        )
        
        if not search_results:
            return AgentResponse(
                agent="expert",
                action="respond",
                message="I don't have enough information in my knowledge base to answer this question accurately. Could you provide more details or rephrase your question?",
                metadata={"no_results": True}
            )
        
        # Step 2: Build context from retrieved chunks
        context_chunks = [
            f"[Source {i+1}: {r.document_name}]\n{r.content}"
            for i, r in enumerate(search_results)
        ]
        context_text = "\n\n".join(context_chunks)
        
        # Step 3: Build prompt with context
        prompt = self._build_rag_prompt(
            query=query,
            context=context_text,
            conversation_history=conversation_history
        )
        
        # Step 4: Generate response
        result = await self.llm.generate_response(
            prompt=prompt,
            temperature=0.3,  # Lower temperature for factual accuracy
            max_tokens=1000
        )
        
        # Step 5: Return structured response
        return AgentResponse(
            agent="expert",
            action="respond",
            message=result.text,
            sources=[
                {
                    "document_id": r.document_id,
                    "document_name": r.document_name,
                    "chunk_id": r.chunk_id,
                    "similarity": r.similarity_score
                }
                for r in search_results
            ],
            metadata={
                "query": query,
                "num_sources": len(search_results),
                "avg_similarity": sum(r.similarity_score for r in search_results) / len(search_results)
            }
        )
    
    def _build_rag_prompt(
        self,
        query: str,
        context: str,
        conversation_history: List[Dict]
    ) -> str:
        """Build RAG prompt for Expert."""
        
        history_text = ""
        if conversation_history:
            history_text = "\n".join([
                f"{turn['role'].title()}: {turn['content']}"
                for turn in conversation_history[-3:]  # Last 3 turns
            ])
        
        return f"""{self.system_prompt}

Context from Knowledge Base:
{context}

Conversation History:
{history_text or "No previous conversation"}

User Question: {query}

Provide a comprehensive answer based on the context above. Include source references."""


class AgentOrchestrator:
    """
    Orchestrates the multi-agent system.
    
    Handles:
    - Agent initialization
    - Message routing
    - Response coordination
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        retrieval_service: RetrievalService,
        embedding_service: EmbeddingService,
        conversation_service: ConversationService,
        enable_multi_agent: bool = True
    ):
        self.conversation_service = conversation_service
        self.enable_multi_agent = enable_multi_agent
        
        if enable_multi_agent:
            # Initialize Expert Agent
            self.expert_agent = ExpertAgent(
                llm_service=llm_service,
                retrieval_service=retrieval_service,
                embedding_service=embedding_service
            )
            
            # Initialize Frontliner Agent with Expert
            self.frontliner_agent = FrontlinerAgent(
                llm_service=llm_service,
                expert_agent=self.expert_agent
            )
        else:
            # Direct mode: single LLM with RAG
            self.expert_agent = ExpertAgent(
                llm_service=llm_service,
                retrieval_service=retrieval_service,
                embedding_service=embedding_service
            )
            self.frontliner_agent = None
    
    async def process_message(
        self,
        user_message: str,
        project_id: int,
        conversation_id: Optional[str] = None
    ) -> AgentResponse:
        """
        Process user message through agent system.
        
        Args:
            user_message: User's message
            project_id: Project ID for context
            conversation_id: Optional conversation ID for history
        
        Returns:
            AgentResponse with final message
        """
        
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
            response = await self.frontliner_agent.process_message(
                user_message=user_message,
                conversation_history=conversation_history,
                project_id=project_id
            )
        else:
            # Direct mode: Expert handles directly
            response = await self.expert_agent.process_query(
                query=user_message,
                conversation_history=conversation_history,
                project_id=project_id
            )
        
        # Save conversation turn
        if conversation_id:
            await self.conversation_service.add_turn(
                conversation_id=conversation_id,
                user_message=user_message,
                assistant_message=response.message,
                context_used=response.sources if hasattr(response, 'sources') else None,
                metadata=response.metadata
            )
        
        return response


# Data models
@dataclass
class AgentResponse:
    """Response from an agent."""
    agent: str  # "frontliner" or "expert"
    action: str  # "respond", "clarify", "call_expert"
    message: str
    sources: Optional[List[Dict]] = None
    metadata: Optional[Dict] = None
```

### Configuration

```bash
# ============================================================================
# Multi-Agent Configuration
# ============================================================================
ENABLE_MULTI_AGENT=true  # Enable 2-tier agent system (default: true)

# Agent Behavior
FRONTLINER_TEMPERATURE=0.3  # Lower for consistent routing
EXPERT_TEMPERATURE=0.3      # Lower for factual accuracy

# Ambiguity Detection
AMBIGUITY_THRESHOLD=0.7     # Confidence threshold for clarity
CLARIFICATION_MAX_ATTEMPTS=2  # Max clarification rounds

# Expert Agent
EXPERT_TOP_K=5              # Number of chunks to retrieve
EXPERT_MIN_SIMILARITY=0.7   # Minimum similarity threshold
```

### Usage Examples

#### Example 1: Simple Greeting

```
User: "Hi there!"

Frontliner Decision:
{
  "action": "respond",
  "message": "Hello! I'm here to help you. What can I assist you with today?",
  "reasoning": "Simple greeting, no Expert needed"
}

Response: "Hello! I'm here to help you. What can I assist you with today?"
```

#### Example 2: Ambiguous Question

```
User: "How do I reset?"

Frontliner Decision:
{
  "action": "clarify",
  "message": "I'd be happy to help you with resetting. Could you please clarify what you'd like to reset? For example: password, account settings, or device?",
  "clarification_needed": "What to reset",
  "reasoning": "Question is ambiguous - 'reset' could mean many things"
}

Response: "I'd be happy to help you with resetting..."

User: "Password reset"

Frontliner Decision:
{
  "action": "call_expert",
  "expert_query": "How do I reset my password?",
  "reasoning": "Clear question now, needs knowledge base"
}

Expert: [Performs RAG, returns answer]

Frontliner: [Formats response]

Response: "To reset your password, follow these steps: 1) Click 'Forgot Password'..."
```

#### Example 3: Knowledge Question

```
User: "What are the payment methods available?"

Frontliner Decision:
{
  "action": "call_expert",
  "expert_query": "What are the payment methods available?",
  "reasoning": "Knowledge-based question, calling Expert"
}

Expert: [Retrieves from docs, generates answer]

Response: "We accept the following payment methods: 1) Credit/Debit cards..."
```

### Benefits of Multi-Agent System

1. **Better UX**: Handles greetings naturally, doesn't over-complicate simple interactions
2. **Clarity**: Detects and resolves ambiguous questions before RAG
3. **Efficiency**: Avoids unnecessary RAG calls for simple queries
4. **Accuracy**: Expert focuses purely on knowledge-based answers
5. **Modularity**: Can enable/disable via configuration
6. **Extensibility**: Easy to add more specialized agents

### When to Use Each Mode

**Direct Mode** (Single Agent):
- Simple use cases
- Always need RAG
- Performance critical
- Minimal conversation

**Multi-Agent Mode** (Frontliner + Expert):
- Customer service
- Complex conversations
- Need clarification
- Better user experience

### LLM Service Interface

```python
class LLMService(ABC):
    """Abstract interface for LLM providers."""
    
    @abstractmethod
    async def generate_response(
        self,
        prompt: str,
        context: List[str],
        conversation_history: Optional[List[Dict]] = None,
        temperature: float = 0.7,
        max_tokens: int = 1000
    ) -> GenerationResult:
        """Generate response using LLM."""
        pass
    
    @abstractmethod
    async def stream_response(
        self,
        prompt: str,
        context: List[str],
        conversation_history: Optional[List[Dict]] = None
    ) -> AsyncIterator[str]:
        """Stream response token by token."""
        pass
    
    @abstractmethod
    async def check_health(self) -> bool:
        """Check LLM service availability."""
        pass
```

### Supported LLM Providers

**1. Google Gemini (Default)**
```python
class GeminiLLMService(LLMService):
    """Google Gemini integration."""
    
    def __init__(self, api_key: str, model: str = "gemini-pro"):
        self.client = genai.GenerativeModel(model)
        self.api_key = api_key
```

**2. OpenAI**
```python
class OpenAILLMService(LLMService):
    """OpenAI GPT integration."""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.client = OpenAI(api_key=api_key)
        self.model = model
```

**3. Anthropic Claude**
```python
class ClaudeLLMService(LLMService):
    """Anthropic Claude integration."""
    
    def __init__(self, api_key: str, model: str = "claude-3-sonnet"):
        self.client = Anthropic(api_key=api_key)
        self.model = model
```

### RAG Generation Pipeline

```python
async def generate_rag_response(
    query: str,
    project_id: int,
    conversation_id: Optional[str] = None,
    stream: bool = False
) -> Union[GenerationResult, AsyncIterator[str]]:
    """
    Complete RAG generation pipeline:
    1. Retrieve relevant context from vector database
    2. Load conversation history (if exists)
    3. Build prompt with context and history
    4. Generate response using LLM
    5. Save conversation turn
    """
    
    # Step 1: Retrieve context
    search_results = await retrieval_service.search(
        query=query,
        project_id=project_id,
        top_k=5,
        min_similarity=0.7
    )
    context_chunks = [r.content for r in search_results]
    
    # Step 2: Load conversation history
    conversation_history = None
    if conversation_id:
        conversation_history = await conversation_service.get_history(
            conversation_id=conversation_id,
            limit=10  # Last 10 turns
        )
    
    # Step 3: Build prompt
    prompt = build_rag_prompt(
        query=query,
        context=context_chunks,
        conversation_history=conversation_history
    )
    
    # Step 4: Generate response
    if stream:
        return llm_service.stream_response(
            prompt=prompt,
            context=context_chunks,
            conversation_history=conversation_history
        )
    else:
        result = await llm_service.generate_response(
            prompt=prompt,
            context=context_chunks,
            conversation_history=conversation_history
        )
        
        # Step 5: Save conversation turn
        if conversation_id:
            await conversation_service.add_turn(
                conversation_id=conversation_id,
                user_message=query,
                assistant_message=result.text,
                context_used=context_chunks,
                metadata=result.metadata
            )
        
        return result
```

### Prompt Template System

```python
class PromptTemplate:
    """Customizable prompt templates for RAG."""
    
    DEFAULT_TEMPLATE = """You are a helpful assistant. Answer the user's question based on the provided context.

Context:
{context}

Conversation History:
{history}

User Question: {query}

Instructions:
- Answer based on the context provided
- If the context doesn't contain relevant information, say so
- Be concise and accurate
- Maintain conversation continuity

Answer:"""
    
    @staticmethod
    def build_prompt(
        query: str,
        context: List[str],
        conversation_history: Optional[List[Dict]] = None,
        template: Optional[str] = None
    ) -> str:
        """Build prompt from template."""
        template = template or PromptTemplate.DEFAULT_TEMPLATE
        
        # Format context
        context_text = "\n\n".join([
            f"[{i+1}] {chunk}" 
            for i, chunk in enumerate(context)
        ])
        
        # Format history
        history_text = ""
        if conversation_history:
            history_text = "\n".join([
                f"User: {turn['user']}\nAssistant: {turn['assistant']}"
                for turn in conversation_history[-5:]  # Last 5 turns
            ])
        
        return template.format(
            context=context_text,
            history=history_text or "No previous conversation",
            query=query
        )
```

## Conversation Management

### Conversation Model

```sql
-- Conversations table
CREATE TABLE conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    platform VARCHAR(50) NOT NULL,  -- 'telegram', 'whatsapp', 'api'
    platform_user_id VARCHAR(255) NOT NULL,  -- External user ID
    platform_chat_id VARCHAR(255),  -- Chat/channel ID
    title VARCHAR(255),
    metadata JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_message_at TIMESTAMP,
    UNIQUE(project_id, platform, platform_user_id, platform_chat_id)
);

-- Conversation turns table
CREATE TABLE conversation_turns (
    id SERIAL PRIMARY KEY,
    conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,  -- 'user' or 'assistant'
    content TEXT NOT NULL,
    context_used JSONB,  -- Retrieved chunks used
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    INDEX idx_conversation_created (conversation_id, created_at)
);

-- Index for fast conversation lookup
CREATE INDEX idx_conversations_platform_user 
ON conversations(project_id, platform, platform_user_id);
```

### Conversation Service

```python
class ConversationService:
    """Manage conversation context and history."""
    
    async def get_or_create_conversation(
        self,
        project_id: int,
        platform: str,
        platform_user_id: str,
        platform_chat_id: Optional[str] = None
    ) -> Conversation:
        """Get existing conversation or create new one."""
        conversation = await self.repo.find_conversation(
            project_id=project_id,
            platform=platform,
            platform_user_id=platform_user_id,
            platform_chat_id=platform_chat_id
        )
        
        if not conversation:
            conversation = await self.repo.create_conversation(
                project_id=project_id,
                platform=platform,
                platform_user_id=platform_user_id,
                platform_chat_id=platform_chat_id
            )
        
        return conversation
    
    async def get_history(
        self,
        conversation_id: str,
        limit: int = 10
    ) -> List[Dict]:
        """Get recent conversation history."""
        turns = await self.repo.get_turns(
            conversation_id=conversation_id,
            limit=limit,
            order_by="created_at DESC"
        )
        
        return [
            {
                "role": turn.role,
                "content": turn.content,
                "timestamp": turn.created_at
            }
            for turn in reversed(turns)
        ]
    
    async def add_turn(
        self,
        conversation_id: str,
        user_message: str,
        assistant_message: str,
        context_used: Optional[List[str]] = None,
        metadata: Optional[Dict] = None
    ) -> None:
        """Add user and assistant turns to conversation."""
        # Add user turn
        await self.repo.create_turn(
            conversation_id=conversation_id,
            role="user",
            content=user_message,
            metadata=metadata
        )
        
        # Add assistant turn
        await self.repo.create_turn(
            conversation_id=conversation_id,
            role="assistant",
            content=assistant_message,
            context_used=context_used,
            metadata=metadata
        )
        
        # Update conversation last_message_at
        await self.repo.update_conversation(
            conversation_id=conversation_id,
            last_message_at=datetime.utcnow()
        )
    
    async def clear_history(
        self,
        conversation_id: str,
        keep_last_n: int = 0
    ) -> None:
        """Clear conversation history, optionally keeping last N turns."""
        await self.repo.delete_turns(
            conversation_id=conversation_id,
            keep_last_n=keep_last_n
        )
```

## Platform Adapters

### Abstract Platform Interface

```python
class PlatformAdapter(ABC):
    """Abstract interface for messaging platforms."""
    
    @abstractmethod
    async def send_message(
        self,
        chat_id: str,
        text: str,
        **kwargs
    ) -> bool:
        """Send message to platform."""
        pass
    
    @abstractmethod
    async def send_typing_action(self, chat_id: str) -> bool:
        """Show typing indicator."""
        pass
    
    @abstractmethod
    async def handle_webhook(self, payload: Dict) -> Optional[IncomingMessage]:
        """Parse incoming webhook payload."""
        pass
```

### Telegram Bot Adapter

```python
class TelegramAdapter(PlatformAdapter):
    """Telegram Bot API integration."""
    
    def __init__(self, bot_token: str):
        self.bot = telegram.Bot(token=bot_token)
    
    async def send_message(
        self,
        chat_id: str,
        text: str,
        parse_mode: str = "Markdown",
        **kwargs
    ) -> bool:
        """Send message via Telegram."""
        try:
            await self.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                **kwargs
            )
            return True
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False
    
    async def send_typing_action(self, chat_id: str) -> bool:
        """Show typing indicator."""
        try:
            await self.bot.send_chat_action(
                chat_id=chat_id,
                action="typing"
            )
            return True
        except Exception:
            return False
    
    async def handle_webhook(self, payload: Dict) -> Optional[IncomingMessage]:
        """Parse Telegram webhook."""
        update = telegram.Update.de_json(payload, self.bot)
        
        if update.message and update.message.text:
            return IncomingMessage(
                platform="telegram",
                platform_user_id=str(update.message.from_user.id),
                platform_chat_id=str(update.message.chat.id),
                text=update.message.text,
                user_name=update.message.from_user.first_name,
                metadata={
                    "message_id": update.message.message_id,
                    "username": update.message.from_user.username
                }
            )
        
        return None
```

### WhatsApp Adapter

```python
class WhatsAppAdapter(PlatformAdapter):
    """WhatsApp Business API integration."""
    
    def __init__(self, api_token: str, phone_number_id: str):
        self.api_token = api_token
        self.phone_number_id = phone_number_id
        self.base_url = "https://graph.facebook.com/v18.0"
    
    async def send_message(
        self,
        chat_id: str,  # Phone number
        text: str,
        **kwargs
    ) -> bool:
        """Send message via WhatsApp."""
        url = f"{self.base_url}/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json"
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": chat_id,
            "type": "text",
            "text": {"body": text}
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            return response.status_code == 200
    
    async def send_typing_action(self, chat_id: str) -> bool:
        """WhatsApp doesn't support typing indicator."""
        return True
    
    async def handle_webhook(self, payload: Dict) -> Optional[IncomingMessage]:
        """Parse WhatsApp webhook."""
        try:
            entry = payload["entry"][0]
            changes = entry["changes"][0]
            value = changes["value"]
            
            if "messages" in value:
                message = value["messages"][0]
                
                if message["type"] == "text":
                    return IncomingMessage(
                        platform="whatsapp",
                        platform_user_id=message["from"],
                        platform_chat_id=message["from"],
                        text=message["text"]["body"],
                        user_name=value["contacts"][0]["profile"]["name"],
                        metadata={
                            "message_id": message["id"],
                            "timestamp": message["timestamp"]
                        }
                    )
        except (KeyError, IndexError) as e:
            logger.error(f"Failed to parse WhatsApp webhook: {e}")
        
        return None
```

### Unified Message Handler

```python
class MessageHandler:
    """Unified handler for all platforms."""
    
    def __init__(
        self,
        conversation_service: ConversationService,
        generation_service: GenerationService,
        platform_adapters: Dict[str, PlatformAdapter]
    ):
        self.conversation_service = conversation_service
        self.generation_service = generation_service
        self.platform_adapters = platform_adapters
    
    async def handle_message(
        self,
        incoming_message: IncomingMessage,
        project_id: int
    ) -> None:
        """Handle incoming message from any platform."""
        
        # Get platform adapter
        adapter = self.platform_adapters.get(incoming_message.platform)
        if not adapter:
            logger.error(f"Unknown platform: {incoming_message.platform}")
            return
        
        try:
            # Show typing indicator
            await adapter.send_typing_action(incoming_message.platform_chat_id)
            
            # Get or create conversation
            conversation = await self.conversation_service.get_or_create_conversation(
                project_id=project_id,
                platform=incoming_message.platform,
                platform_user_id=incoming_message.platform_user_id,
                platform_chat_id=incoming_message.platform_chat_id
            )
            
            # Generate response using RAG
            result = await self.generation_service.generate_rag_response(
                query=incoming_message.text,
                project_id=project_id,
                conversation_id=str(conversation.id)
            )
            
            # Send response
            await adapter.send_message(
                chat_id=incoming_message.platform_chat_id,
                text=result.text
            )
            
        except Exception as e:
            logger.error(f"Error handling message: {e}", exc_info=True)
            
            # Send error message to user
            await adapter.send_message(
                chat_id=incoming_message.platform_chat_id,
                text="Sorry, I encountered an error. Please try again."
            )
```

### API Endpoints for Platforms

```python
# Telegram webhook
@router.post("/webhooks/telegram/{project_id}")
async def telegram_webhook(
    project_id: int,
    payload: Dict,
    message_handler: MessageHandler = Depends(get_message_handler)
):
    """Handle Telegram webhook."""
    adapter = get_telegram_adapter(project_id)
    incoming_message = await adapter.handle_webhook(payload)
    
    if incoming_message:
        # Process asynchronously
        asyncio.create_task(
            message_handler.handle_message(incoming_message, project_id)
        )
    
    return {"ok": True}

# WhatsApp webhook
@router.post("/webhooks/whatsapp/{project_id}")
async def whatsapp_webhook(
    project_id: int,
    payload: Dict,
    message_handler: MessageHandler = Depends(get_message_handler)
):
    """Handle WhatsApp webhook."""
    adapter = get_whatsapp_adapter(project_id)
    incoming_message = await adapter.handle_webhook(payload)
    
    if incoming_message:
        # Process asynchronously
        asyncio.create_task(
            message_handler.handle_message(incoming_message, project_id)
        )
    
    return {"ok": True}

# Generic API endpoint
@router.post("/api/v1/projects/{project_id}/chat")
async def chat_api(
    project_id: int,
    request: ChatRequest,
    generation_service: GenerationService = Depends(get_generation_service)
):
    """Generic chat API endpoint."""
    result = await generation_service.generate_rag_response(
        query=request.message,
        project_id=project_id,
        conversation_id=request.conversation_id,
        stream=request.stream
    )
    
    if request.stream:
        return StreamingResponse(
            result,
            media_type="text/event-stream"
        )
    else:
        return {
            "response": result.text,
            "conversation_id": request.conversation_id,
            "sources": result.sources,
            "metadata": result.metadata
        }
```

## Configuration for Generation & Platforms

### Environment Variables

```bash
# ============================================================================
# LLM Configuration
# ============================================================================
LLM_PROVIDER=gemini  # or "openai", "anthropic"
LLM_MODEL=gemini-pro  # or "gpt-4", "claude-3-sonnet"
LLM_TEMPERATURE=0.7
LLM_MAX_TOKENS=1000

# API Keys
GOOGLE_API_KEY=your_gemini_api_key
OPENAI_API_KEY=your_openai_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key

# ============================================================================
# Conversation Configuration
# ============================================================================
CONVERSATION_HISTORY_LIMIT=10  # Number of turns to keep in context
CONVERSATION_TIMEOUT_HOURS=24  # Auto-archive after inactivity

# ============================================================================
# Platform Configuration
# ============================================================================
# Telegram
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_WEBHOOK_URL=https://your-domain.com/webhooks/telegram

# WhatsApp
WHATSAPP_API_TOKEN=your_whatsapp_token
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id
WHATSAPP_WEBHOOK_URL=https://your-domain.com/webhooks/whatsapp
WHATSAPP_VERIFY_TOKEN=your_verify_token

# ============================================================================
# RAG Generation Configuration
# ============================================================================
RAG_TOP_K=5  # Number of chunks to retrieve
RAG_MIN_SIMILARITY=0.7  # Minimum similarity threshold
RAG_PROMPT_TEMPLATE=default  # or path to custom template
```

## Extension Points

### Custom Document Extractors

```python
# app/services/extractors/custom_extractor.py
class CustomExtractor(DocumentExtractor):
    """Extract text from custom document format."""
    
    def can_handle(self, file_type: str) -> bool:
        return file_type in ["custom", "proprietary"]
    
    async def extract(self, file_path: str) -> ExtractionResult:
        # Custom extraction logic
        pass
```

### Custom Embedding Models

```python
# app/services/embeddings/custom_embedding.py
class CustomEmbedding(EmbeddingService):
    """Use custom embedding model."""
    
    async def generate_embedding(self, text: str) -> List[float]:
        # Custom embedding logic
        pass
```

### Custom Retrieval Strategies

```python
# app/services/retrieval/custom_retrieval.py
class CustomRetrieval(RetrievalService):
    """Implement custom retrieval logic."""
    
    async def retrieve(
        self, 
        query: str, 
        project_id: int, 
        **kwargs
    ) -> List[SearchResult]:
        # Custom retrieval logic
        pass
```

### Custom LLM Providers

```python
# app/services/llm/custom_llm.py
class CustomLLMService(LLMService):
    """Integrate custom LLM provider."""
    
    async def generate_response(
        self,
        prompt: str,
        context: List[str],
        **kwargs
    ) -> GenerationResult:
        # Custom LLM integration
        pass
```

### Custom Platform Adapters

```python
# app/services/platforms/custom_platform.py
class CustomPlatformAdapter(PlatformAdapter):
    """Integrate custom messaging platform."""
    
    async def send_message(self, chat_id: str, text: str, **kwargs) -> bool:
        # Custom platform integration
        pass
```

## Documentation Structure

```
docs/
├── README.md                    # Quick start guide
├── ARCHITECTURE.md              # This document
├── CUSTOMIZATION_GUIDE.md       # How to customize
├── API_REFERENCE.md             # API documentation
├── DEPLOYMENT.md                # Deployment guides
├── DEVELOPMENT.md               # Development workflow
├── TROUBLESHOOTING.md           # Common issues
└── examples/
    ├── custom_extractor.py
    ├── custom_embedding.py
    └── custom_retrieval.py
```

This design provides a solid foundation for transforming Qelas AI into a reusable RAG Factory Template while maintaining production-readiness and developer experience.
