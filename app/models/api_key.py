"""
API Key model for authentication.

API keys provide secure, project-scoped authentication for the RAG API.
"""

from datetime import datetime, timezone
from typing import Dict, Any, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    CheckConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class APIKey(Base):
    """
    API Key model for authentication.
    
    API keys are used to authenticate requests to the RAG API.
    Each key is scoped to a specific project and can have custom
    rate limits and expiration dates.
    
    Security:
    - Keys are stored as bcrypt hashes (never plaintext)
    - Only the key_prefix is stored for identification
    - Full key is shown only once at generation
    
    Attributes:
        id: Primary key
        project_id: Foreign key to projects table
        key_hash: Bcrypt hash of the full API key
        key_prefix: First 12 characters of key (for identification)
        name: Human-readable name for the key
        description: Optional description
        expires_at: Optional expiration timestamp
        last_used_at: Timestamp of last use
        is_active: Whether the key is active (can be revoked)
        rate_limit_override: Optional custom rate limit (requests per minute)
        metadata: Additional JSON metadata
        created_at: Timestamp when key was created
        updated_at: Timestamp when key was last updated
    
    Relationships:
        project: The project this key belongs to
    
    Example:
        Full key: "rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
        key_prefix: "rag_abc12345"
        key_hash: "$2b$12$..." (bcrypt hash)
    """
    
    __tablename__ = "api_keys"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign key to project
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # API key data (security)
    key_hash = Column(String(255), nullable=False)
    key_prefix = Column(String(12), nullable=False, index=True)
    
    # Key metadata
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    
    # Expiration and usage
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    
    # Status
    is_active = Column(Boolean, nullable=False, server_default='true')
    
    # Rate limiting
    rate_limit_override = Column(Integer, nullable=True)
    
    # Additional metadata (named 'extra_metadata' to avoid SQLAlchemy reserved name)
    extra_metadata = Column("metadata", JSONB, nullable=False, server_default='{}')
    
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
    # project = relationship("Project", back_populates="api_keys")
    
    # Check constraints
    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) > 0",
            name="chk_api_keys_name_not_empty"
        ),
        CheckConstraint(
            "length(trim(key_hash)) > 0",
            name="chk_api_keys_key_hash_not_empty"
        ),
        CheckConstraint(
            "length(trim(key_prefix)) > 0",
            name="chk_api_keys_key_prefix_not_empty"
        ),
        CheckConstraint(
            "rate_limit_override IS NULL OR rate_limit_override > 0",
            name="chk_api_keys_rate_limit_positive"
        ),
    )
    
    def __repr__(self) -> str:
        return f"<APIKey(id={self.id}, name='{self.name}', prefix='{self.key_prefix}')>"
    
    def to_dict(self, include_sensitive: bool = False) -> Dict[str, Any]:
        """
        Convert API key to dictionary representation.
        
        Args:
            include_sensitive: Whether to include key_hash (default: False)
        
        Returns:
            Dictionary representation of the API key
        """
        data = {
            "id": self.id,
            "project_id": self.project_id,
            "key_prefix": self.key_prefix,
            "name": self.name,
            "description": self.description,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "is_active": self.is_active,
            "rate_limit_override": self.rate_limit_override,
            "metadata": self.extra_metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        
        if include_sensitive:
            data["key_hash"] = self.key_hash
        
        return data
    
    def is_expired(self) -> bool:
        """
        Check if the API key has expired.

        Returns:
            True if expired, False otherwise
        """
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) > self.expires_at
    
    def is_valid(self) -> bool:
        """
        Check if the API key is valid (active and not expired).
        
        Returns:
            True if valid, False otherwise
        """
        return self.is_active and not self.is_expired()
    
    def update_last_used(self) -> None:
        """Update the last_used_at timestamp to now."""
        self.last_used_at = datetime.now(timezone.utc)
    
    def revoke(self) -> None:
        """Revoke the API key (set is_active to False)."""
        self.is_active = False
