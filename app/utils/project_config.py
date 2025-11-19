"""
Utility functions for working with project configuration.

Provides helper functions to load and apply project-specific configuration.
"""

from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.document import Document
from app.services.project_config_service import ProjectConfigService


async def get_project_for_document(
    document_id: int,
    db: AsyncSession
) -> Optional[Project]:
    """
    Get the project associated with a document.
    
    Args:
        document_id: Document ID
        db: Database session
    
    Returns:
        Optional[Project]: Project if found, None otherwise
    """
    from sqlalchemy import select
    from app.repositories.document_repository import DocumentRepository
    from app.repositories.project_repository import ProjectRepository
    
    # Get document
    doc_repo = DocumentRepository(db)
    document = await doc_repo.get_by_id(document_id)
    
    if not document or not document.project_id:
        return None
    
    # Get project
    project_repo = ProjectRepository(db)
    project = await project_repo.get_by_id(document.project_id)
    
    return project


async def get_config_for_document(
    document_id: int,
    db: AsyncSession
) -> ProjectConfigService:
    """
    Get configuration service for a document's project.
    
    Args:
        document_id: Document ID
        db: Database session
    
    Returns:
        ProjectConfigService: Configuration service with project overrides
    """
    project = await get_project_for_document(document_id, db)
    return ProjectConfigService(project)


def merge_config_with_defaults(
    project_config: Dict[str, Any],
    defaults: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Merge project configuration with default values.
    
    Project config takes precedence over defaults.
    
    Args:
        project_config: Project-specific configuration
        defaults: Default configuration values
    
    Returns:
        Dict: Merged configuration
    """
    merged = defaults.copy()
    merged.update(project_config)
    return merged


def apply_project_config_to_processing(
    project: Optional[Project],
    processing_params: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Apply project configuration overrides to processing parameters.
    
    Args:
        project: Project with configuration
        processing_params: Base processing parameters
    
    Returns:
        Dict: Processing parameters with project overrides applied
    """
    if not project or not project.config:
        return processing_params
    
    config_service = ProjectConfigService(project)
    
    # Apply chunking config
    if "chunk_size" in processing_params:
        processing_params["chunk_size"] = config_service.get_config(
            "chunk_size",
            processing_params["chunk_size"]
        )
    
    if "chunk_overlap" in processing_params:
        processing_params["chunk_overlap"] = config_service.get_config(
            "chunk_overlap",
            processing_params["chunk_overlap"]
        )
    
    if "chunking_strategy" in processing_params:
        processing_params["chunking_strategy"] = config_service.get_config(
            "chunking_strategy",
            processing_params["chunking_strategy"]
        )
    
    # Apply embedding config
    if "embedding_model" in processing_params:
        processing_params["embedding_model"] = config_service.get_config(
            "embedding_model",
            processing_params["embedding_model"]
        )
    
    return processing_params
