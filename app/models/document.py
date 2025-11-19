"""
Document models for RAG system.

Defines models for documents, chunks, and processing jobs.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    CheckConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector

from app.core.database import Base


class DocumentStatus(str, Enum):
    """Document processing status enum."""
    
    pending = "PENDING"
    processing = "PROCESSING"
    completed = "COMPLETED"
    failed = "FAILED"
    deleted = "DELETED"


class Document(Base):
    """
    Document model for uploaded files.

    Represents a document uploaded to the system for processing.
    Each document belongs to a project.

    Attributes:
        id: Primary key
        filename: Stored filename
        original_filename: Original upload filename
        file_path: Path in storage backend (MinIO/S3)
        file_size: File size in bytes
        mime_type: MIME type
        title: Extracted document title
        author: Extracted document author
        page_count: Number of pages
        status: Processing status (completed, failed, processing)
        metadata: Additional metadata (JSON)
        created_at: Creation timestamp
        updated_at: Last update timestamp
        project_id: Foreign key to projects table

    Relationships:
        project: Project the document belongs to
        chunks: List of document chunks
    """

    __tablename__ = "documents"

    # Primary key
    id = Column(Integer, primary_key=True, index=True)

    # Foreign key
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    # File information
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer, nullable=True)
    mime_type = Column(String(100), nullable=True)

    # Extracted metadata
    title = Column(String(500), nullable=True)
    author = Column(String(255), nullable=True)
    page_count = Column(Integer, nullable=False, server_default="0")

    # Processing status
    status = Column(String(50), nullable=False, server_default="completed", index=True)

    # Additional metadata (named 'extra_metadata' to avoid SQLAlchemy reserved name)
    extra_metadata = Column("metadata", JSONB, nullable=False, server_default="{}")

    # Timestamps
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    # Relationships
    # project = relationship("Project", back_populates="documents")
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Document(id={self.id}, filename='{self.filename}', status='{self.status}')>"


class Chunk(Base):
    """
    Chunk model for document text segments with embeddings.

    Represents a chunk of text extracted from a document.
    Each chunk has an embedding vector for semantic search.

    Attributes:
        id: Primary key
        document_id: Foreign key to documents table
        project_id: Foreign key to projects table
        chunk_text: Text content of the chunk
        chunk_index: Sequential index within document
        page_number: Page number (for source attribution)
        start_char: Start character position in document
        end_char: End character position in document
        embedding: Vector embedding (pgvector) for semantic search
        token_count: Number of tokens
        char_count: Number of characters
        metadata: Additional metadata (JSON)
        created_at: Creation timestamp

    Relationships:
        document: Parent document
        project: Project the chunk belongs to
    """

    __tablename__ = "chunks"

    # Primary key
    id = Column(Integer, primary_key=True, index=True)

    # Foreign keys
    document_id = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Chunk content
    chunk_text = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)

    # Position tracking (for source attribution)
    page_number = Column(Integer, nullable=True)
    start_char = Column(Integer, nullable=True)
    end_char = Column(Integer, nullable=True)

    # Vector embedding for semantic search
    embedding = Column(Vector(384), nullable=True)

    # Statistics
    token_count = Column(Integer, nullable=True)
    char_count = Column(Integer, nullable=True)

    # Additional metadata (named 'extra_metadata' to avoid SQLAlchemy reserved name)
    extra_metadata = Column("metadata", JSONB, nullable=False, server_default="{}")

    # Timestamps
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    # Relationships
    document = relationship("Document", back_populates="chunks")
    # project = relationship("Project", back_populates="chunks")

    # Check constraints
    __table_args__ = (
        CheckConstraint(
            "length(trim(chunk_text)) > 0",
            name="chk_chunks_text_not_empty"
        ),
    )

    def __repr__(self) -> str:
        return f"<Chunk(id={self.id}, document_id={self.document_id}, index={self.chunk_index})>"


# Keep old name for backward compatibility
DocumentChunk = Chunk


class ProcessingJob(Base):
    """
    Processing job model for tracking document processing tasks.

    Represents a Celery job that processes a document.
    Tracks progress, status, and results of processing workflows.

    Attributes:
        id: Primary key
        job_id: Celery task ID
        document_id: Foreign key to documents table
        job_type: Type of job (e.g., "complete_pipeline", "extract_text", "chunk", "embed")
        status: Job status (pending, processing, completed, failed)
        progress_percent: Progress percentage (0-100)
        progress_message: Human-readable progress message
        error_message: Error message if job failed
        created_at: Job creation timestamp
        started_at: Job start timestamp
        completed_at: Job completion timestamp

    Relationships:
        document: Document being processed
    """

    __tablename__ = "processing_jobs"

    # Primary key
    id = Column(Integer, primary_key=True, index=True)

    # Celery job ID
    job_id = Column(String(255), nullable=False, unique=True, index=True)

    # Foreign key
    document_id = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Job information
    job_type = Column(String(50), nullable=False)
    status = Column(String(50), nullable=False, server_default="pending", index=True)
    progress_percent = Column(Integer, nullable=False, server_default="0")
    progress_message = Column(String(500), nullable=True)
    error_message = Column(Text, nullable=True)

    # Timestamps
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    document = relationship("Document", backref="processing_jobs")

    def __repr__(self) -> str:
        return f"<ProcessingJob(id={self.id}, job_id='{self.job_id}', status='{self.status}')>"
