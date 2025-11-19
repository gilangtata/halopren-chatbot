"""
Document API Schemas

Pydantic models for document API request/response validation.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

from app.models.document import DocumentStatus


# ============================================================================
# Document Schemas
# ============================================================================

class DocumentBase(BaseModel):
    """Base document schema."""
    filename: str
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None


class DocumentCreate(DocumentBase):
    """Schema for document creation."""
    file_path: str
    file_size: int
    mime_type: str
    original_filename: str
    project_id: int
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentUpdate(BaseModel):
    """Schema for document updates."""
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class DocumentResponse(DocumentBase):
    """Schema for document response."""
    id: int
    project_id: int
    original_filename: str
    file_path: str
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    status: str
    page_count: int = 0
    created_at: datetime
    updated_at: datetime
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class DocumentListResponse(BaseModel):
    """Schema for document list response."""
    documents: List[DocumentResponse]
    total: int
    page: int
    page_size: int


# ============================================================================
# Chunk Schemas
# ============================================================================

class ChunkBase(BaseModel):
    """Base chunk schema."""
    chunk_text: str
    chunk_index: int
    token_count: int


class ChunkResponse(ChunkBase):
    """Schema for chunk response."""
    id: int
    document_id: int
    char_count: int
    start_char: int
    end_char: int
    page_number: Optional[int] = None
    embedding_model: Optional[str] = None
    has_embedding: bool = Field(default=False)
    metadata: Dict[str, Any]  # Now directly 'metadata' in model (renamed from chunk_metadata)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ChunkWithSimilarity(ChunkResponse):
    """Schema for chunk with similarity score."""
    similarity: float


# ============================================================================
# Processing Job Schemas
# ============================================================================

class ProcessingJobResponse(BaseModel):
    """Schema for processing job response."""
    id: int
    job_id: str
    document_id: int
    job_type: str
    status: str
    progress_percent: float  # Changed from int to float to match model
    progress_message: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Processing Request/Response Schemas
# ============================================================================

class ProcessDocumentRequest(BaseModel):
    """Schema for document processing request."""
    chunk_size: int = Field(default=750, ge=100, le=2000)
    chunk_overlap: int = Field(default=75, ge=0, le=500)
    chunking_strategy: str = Field(default="semantic")
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2"
    )
    batch_size: int = Field(default=32, ge=1, le=128)


class ProcessDocumentResponse(BaseModel):
    """Schema for document processing response."""
    document_id: int
    job_id: str
    status: str
    message: str


class ProcessingStatusResponse(BaseModel):
    """Schema for processing status response."""
    document_id: int
    document_status: DocumentStatus
    jobs: List[ProcessingJobResponse]
    overall_progress: float
    is_processing: bool
    is_completed: bool
    has_errors: bool


# ============================================================================
# Statistics Schemas
# ============================================================================

class DocumentStatistics(BaseModel):
    """Schema for document statistics."""
    total_documents: int
    total_pages: int
    total_characters: int
    total_chunks: int
    by_status: Dict[str, int]


# ============================================================================
# Search Schemas
# ============================================================================

class SearchRequest(BaseModel):
    """Schema for semantic search request."""
    query: str = Field(..., min_length=1, max_length=5000)
    top_k: int = Field(default=10, ge=1, le=100)
    document_id: Optional[int] = None
    min_similarity: float = Field(default=0.0, ge=0.0, le=1.0)


class SearchResponse(BaseModel):
    """Schema for search response."""
    query: str
    results: List[ChunkWithSimilarity]
    total_results: int
    search_time_ms: float
