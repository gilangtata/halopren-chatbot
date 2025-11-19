"""
Pydantic schemas for API key management.

Defines request and response models for API key operations.
"""

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, field_validator


class APIKeyCreate(BaseModel):
    """
    Schema for creating a new API key.
    
    Attributes:
        name: Human-readable name for the key
        description: Optional description
        expires_at: Optional expiration timestamp
        rate_limit_override: Optional custom rate limit (requests per minute)
        metadata: Additional JSON metadata
    """
    
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Human-readable name for the API key",
        examples=["Production API Key", "Development Key", "Mobile App Key"]
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional description of the key's purpose",
        examples=["Used by production mobile app", "Development testing key"]
    )
    expires_at: Optional[datetime] = Field(
        None,
        description="Optional expiration timestamp (ISO 8601 format)",
        examples=["2025-12-31T23:59:59Z"]
    )
    rate_limit_override: Optional[int] = Field(
        None,
        gt=0,
        description="Optional custom rate limit in requests per minute",
        examples=[100, 1000]
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional JSON metadata",
        examples=[{"environment": "production", "app_version": "1.0.0"}]
    )
    
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate name is not empty after stripping whitespace."""
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        return v.strip()


class APIKeyUpdate(BaseModel):
    """
    Schema for updating an existing API key.
    
    All fields are optional. Only provided fields will be updated.
    
    Attributes:
        name: New name for the key
        description: New description
        is_active: Whether the key is active (use to revoke/activate)
        rate_limit_override: New rate limit override
        metadata: New metadata (replaces existing)
    """
    
    name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=255,
        description="New name for the API key"
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="New description"
    )
    is_active: Optional[bool] = Field(
        None,
        description="Set to false to revoke the key"
    )
    rate_limit_override: Optional[int] = Field(
        None,
        gt=0,
        description="New rate limit override"
    )
    metadata: Optional[Dict[str, Any]] = Field(
        None,
        description="New metadata (replaces existing)"
    )
    
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        """Validate name is not empty after stripping whitespace."""
        if v is not None and not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        return v.strip() if v else None


class APIKeyResponse(BaseModel):
    """
    Schema for API key response (without sensitive data).
    
    Used for listing and retrieving API keys.
    Does not include the full key or key hash.
    
    Attributes:
        id: API key ID
        project_id: Associated project ID
        key_prefix: First 12 characters of the key (for identification)
        name: Human-readable name
        description: Optional description
        expires_at: Optional expiration timestamp
        last_used_at: Timestamp of last use
        is_active: Whether the key is active
        rate_limit_override: Optional custom rate limit
        metadata: Additional JSON metadata
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """
    
    id: int
    project_id: int
    key_prefix: str
    name: str
    description: Optional[str]
    expires_at: Optional[datetime]
    last_used_at: Optional[datetime]
    is_active: bool
    rate_limit_override: Optional[int]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "project_id": 1,
                "key_prefix": "rag_abc12345",
                "name": "Production API Key",
                "description": "Used by production mobile app",
                "expires_at": "2025-12-31T23:59:59Z",
                "last_used_at": "2025-11-12T10:30:00Z",
                "is_active": True,
                "rate_limit_override": 100,
                "metadata": {"environment": "production"},
                "created_at": "2025-01-01T00:00:00Z",
                "updated_at": "2025-01-01T00:00:00Z"
            }
        }
    }


class APIKeyCreateResponse(APIKeyResponse):
    """
    Schema for API key creation response.
    
    Includes the full API key (shown only once).
    
    Attributes:
        full_key: The complete API key (shown only once at creation)
        All other attributes from APIKeyResponse
    """
    
    full_key: str = Field(
        ...,
        description="The complete API key. SAVE THIS - it will not be shown again!",
        examples=["rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"]
    )
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "project_id": 1,
                "key_prefix": "rag_abc12345",
                "full_key": "rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234",
                "name": "Production API Key",
                "description": "Used by production mobile app",
                "expires_at": None,
                "last_used_at": None,
                "is_active": True,
                "rate_limit_override": None,
                "metadata": {},
                "created_at": "2025-11-12T10:30:00Z",
                "updated_at": "2025-11-12T10:30:00Z"
            }
        }
    }


class APIKeyListResponse(BaseModel):
    """
    Schema for listing API keys.
    
    Attributes:
        total: Total number of API keys
        items: List of API keys
    """
    
    total: int = Field(..., description="Total number of API keys")
    items: list[APIKeyResponse] = Field(..., description="List of API keys")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "total": 2,
                "items": [
                    {
                        "id": 1,
                        "project_id": 1,
                        "key_prefix": "rag_abc12345",
                        "name": "Production API Key",
                        "description": "Used by production mobile app",
                        "expires_at": None,
                        "last_used_at": "2025-11-12T10:30:00Z",
                        "is_active": True,
                        "rate_limit_override": None,
                        "metadata": {},
                        "created_at": "2025-01-01T00:00:00Z",
                        "updated_at": "2025-01-01T00:00:00Z"
                    },
                    {
                        "id": 2,
                        "project_id": 1,
                        "key_prefix": "rag_xyz98765",
                        "name": "Development Key",
                        "description": "For testing",
                        "expires_at": "2025-12-31T23:59:59Z",
                        "last_used_at": None,
                        "is_active": True,
                        "rate_limit_override": 1000,
                        "metadata": {"environment": "development"},
                        "created_at": "2025-01-02T00:00:00Z",
                        "updated_at": "2025-01-02T00:00:00Z"
                    }
                ]
            }
        }
    }
