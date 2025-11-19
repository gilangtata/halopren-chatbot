"""
Pydantic schemas for project API endpoints.

Defines request and response models for project operations.
"""

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, field_validator


class ProjectBase(BaseModel):
    """Base project schema with common fields."""
    
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Project name (unique)"
    )
    description: Optional[str] = Field(
        None,
        description="Project description"
    )
    config: Dict[str, Any] = Field(
        default_factory=dict,
        description="Project configuration overrides"
    )
    
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate project name is not empty after stripping."""
        if not v or not v.strip():
            raise ValueError("Project name cannot be empty")
        return v.strip()


class ProjectCreate(ProjectBase):
    """Schema for creating a new project."""
    
    slug: Optional[str] = Field(
        None,
        min_length=1,
        max_length=255,
        pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$",
        description="URL-safe slug (auto-generated if not provided)"
    )
    is_active: bool = Field(
        default=True,
        description="Whether the project is active"
    )


class ProjectUpdate(BaseModel):
    """Schema for updating a project."""
    
    name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=255,
        description="Project name"
    )
    description: Optional[str] = Field(
        None,
        description="Project description"
    )
    config: Optional[Dict[str, Any]] = Field(
        None,
        description="Project configuration (replaces existing config)"
    )
    is_active: Optional[bool] = Field(
        None,
        description="Whether the project is active"
    )
    
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        """Validate project name is not empty after stripping."""
        if v is not None:
            if not v or not v.strip():
                raise ValueError("Project name cannot be empty")
            return v.strip()
        return v


class ProjectConfigUpdate(BaseModel):
    """Schema for updating project configuration."""
    
    config: Dict[str, Any] = Field(
        ...,
        description="Configuration updates (merged with existing config)"
    )


class ProjectResponse(BaseModel):
    """Schema for project response."""
    
    id: int = Field(..., description="Project ID")
    name: str = Field(..., description="Project name")
    slug: str = Field(..., description="URL-safe slug")
    description: Optional[str] = Field(None, description="Project description")
    config: Dict[str, Any] = Field(..., description="Project configuration")
    is_active: bool = Field(..., description="Whether the project is active")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    
    model_config = {
        "from_attributes": True
    }


class ProjectListResponse(BaseModel):
    """Schema for paginated project list response."""
    
    projects: list[ProjectResponse] = Field(..., description="List of projects")
    total: int = Field(..., description="Total number of projects")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    
    @property
    def total_pages(self) -> int:
        """Calculate total number of pages."""
        if self.page_size == 0:
            return 0
        return (self.total + self.page_size - 1) // self.page_size


class ProjectStatistics(BaseModel):
    """Schema for project statistics."""

    total_projects: int = Field(..., description="Total number of projects")
    active_projects: int = Field(..., description="Number of active projects")
    inactive_projects: int = Field(..., description="Number of inactive projects")


class APIKeyInfo(BaseModel):
    """Schema for API key information in project creation response."""

    id: int = Field(..., description="API key ID")
    name: str = Field(..., description="API key name")
    key_prefix: str = Field(..., description="Key prefix for identification")
    full_key: str = Field(
        ...,
        description="The complete API key. SAVE THIS - it will not be shown again!"
    )
    created_at: datetime = Field(..., description="Creation timestamp")

    model_config = {
        "from_attributes": True
    }


class ProjectCreateResponse(BaseModel):
    """Schema for project creation response with auto-generated API key."""

    project: ProjectResponse = Field(..., description="Created project details")
    api_key: APIKeyInfo = Field(
        ...,
        description="Auto-generated API key for the project. SAVE THE full_key - it won't be shown again!"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "project": {
                    "id": 1,
                    "name": "My RAG Project",
                    "slug": "my-rag-project",
                    "description": "Project for customer support",
                    "config": {},
                    "is_active": True,
                    "created_at": "2025-11-15T10:30:00Z",
                    "updated_at": "2025-11-15T10:30:00Z"
                },
                "api_key": {
                    "id": 1,
                    "name": "Default API Key",
                    "key_prefix": "rag_abc12345",
                    "full_key": "rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234",
                    "created_at": "2025-11-15T10:30:00Z"
                }
            }
        }
    }
