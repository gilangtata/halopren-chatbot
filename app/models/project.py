"""
Project model for multi-project support.

Each project represents an isolated workspace with its own documents,
API keys, and configuration settings.
"""

from datetime import datetime
from typing import Dict, Any, List

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship, attributes
from sqlalchemy.sql import func

from app.core.database import Base


class Project(Base):
    """
    Project model for multi-tenant support.
    
    A project is an isolated workspace that contains:
    - Documents and document chunks
    - API keys for authentication
    - Configuration overrides (chunk size, embedding model, etc.)
    
    Attributes:
        id: Primary key
        name: Human-readable project name (unique)
        slug: URL-safe identifier (unique, lowercase, alphanumeric + hyphens)
        description: Optional project description
        config: JSON configuration overrides
        is_active: Whether the project is active
        created_at: Timestamp when project was created
        updated_at: Timestamp when project was last updated
    
    Relationships:
        api_keys: List of API keys associated with this project
        documents: List of documents in this project
        document_chunks: List of document chunks in this project
    
    Example config:
        {
            "chunk_size": 750,
            "chunk_overlap": 75,
            "chunking_strategy": "semantic",
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
            "max_documents": 1000,
            "allowed_file_types": ["pdf", "txt", "docx"]
        }
    """
    
    __tablename__ = "projects"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Project identification
    name = Column(String(255), nullable=False, unique=True, index=True)
    slug = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    
    # Configuration (JSON)
    config = Column(JSONB, nullable=False, server_default='{}')
    
    # Status
    is_active = Column(Boolean, nullable=False, server_default='true', index=True)
    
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
    
    # Relationships (will be defined when other models are created)
    # api_keys = relationship("APIKey", back_populates="project", cascade="all, delete-orphan")
    # documents = relationship("Document", back_populates="project", cascade="all, delete-orphan")
    # document_chunks = relationship("DocumentChunk", back_populates="project", cascade="all, delete-orphan")
    # conversations = relationship("Conversation", back_populates="project", cascade="all, delete-orphan")
    
    # Check constraints
    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) > 0",
            name="chk_projects_name_not_empty"
        ),
        CheckConstraint(
            "length(trim(slug)) > 0",
            name="chk_projects_slug_not_empty"
        ),
        CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'",
            name="chk_projects_slug_format"
        ),
    )
    
    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name='{self.name}', slug='{self.slug}')>"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert project to dictionary representation."""
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "description": self.description,
            "config": self.config,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    def get_config_value(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value with fallback to default.
        
        Args:
            key: Configuration key
            default: Default value if key not found
        
        Returns:
            Configuration value or default
        """
        return self.config.get(key, default)
    
    def update_config(self, updates: Dict[str, Any]) -> None:
        """
        Update project configuration.

        Args:
            updates: Dictionary of configuration updates
        """
        if self.config is None:
            self.config = {}

        # Create a new dictionary to trigger SQLAlchemy's change detection
        # In-place updates to JSONB fields don't trigger dirty tracking
        new_config = dict(self.config)
        new_config.update(updates)
        self.config = new_config

        # Mark the attribute as modified to ensure SQLAlchemy detects the change
        attributes.flag_modified(self, 'config')
