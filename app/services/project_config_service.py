"""
Project Configuration Service

Handles loading and merging project-specific configuration with global defaults.
"""

from typing import Any, Dict, Optional

from app.core.config import settings
from app.models.project import Project


class ProjectConfigService:
    """
    Service for managing project-level configuration overrides.
    
    Provides methods to load project configuration and merge it with
    global defaults from environment variables.
    """
    
    def __init__(self, project: Optional[Project] = None):
        """
        Initialize configuration service.
        
        Args:
            project: Optional project to load configuration from
        """
        self.project = project
    
    def get_config(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value with project override support.
        
        Priority order:
        1. Project-specific config (from database)
        2. Global default (from environment variables)
        3. Provided default value
        
        Args:
            key: Configuration key
            default: Default value if not found
        
        Returns:
            Configuration value
        """
        # Try project config first
        if self.project and self.project.config:
            if key in self.project.config:
                return self.project.config[key]
        
        # Try global settings
        if hasattr(settings, key):
            return getattr(settings, key)
        
        # Return default
        return default
    
    def get_chunking_config(self) -> Dict[str, Any]:
        """
        Get chunking configuration with project overrides.
        
        Returns:
            Dict with chunking configuration:
            - chunk_size: Size of text chunks
            - chunk_overlap: Overlap between chunks
            - chunking_strategy: Strategy to use (semantic, fixed, recursive)
        """
        return {
            "chunk_size": self.get_config("chunk_size", settings.default_chunk_size),
            "chunk_overlap": self.get_config("chunk_overlap", settings.default_chunk_overlap),
            "chunking_strategy": self.get_config("chunking_strategy", settings.default_chunking_strategy),
        }
    
    def get_embedding_config(self) -> Dict[str, Any]:
        """
        Get embedding configuration with project overrides.
        
        Returns:
            Dict with embedding configuration:
            - embedding_provider: Provider to use (sentence-transformers, openai)
            - embedding_model: Model name
            - vector_dimensions: Vector dimensions
        """
        return {
            "embedding_provider": self.get_config("embedding_provider", settings.embedding_provider),
            "embedding_model": self.get_config("embedding_model", settings.embedding_model),
            "vector_dimensions": self.get_config("vector_dimensions", settings.vector_dimensions),
        }
    
    def get_generation_config(self) -> Dict[str, Any]:
        """
        Get generation configuration with project overrides.
        
        Returns:
            Dict with generation configuration:
            - llm_provider: LLM provider (gemini, openai, anthropic)
            - llm_model: Model name
            - llm_temperature: Temperature setting
            - llm_max_tokens: Maximum tokens
            - rag_top_k: Number of chunks to retrieve
            - rag_min_similarity: Minimum similarity threshold
        """
        return {
            "llm_provider": self.get_config("llm_provider", settings.llm_provider),
            "llm_model": self.get_config("llm_model", settings.llm_model),
            "llm_temperature": self.get_config("llm_temperature", settings.llm_temperature),
            "llm_max_tokens": self.get_config("llm_max_tokens", settings.llm_max_tokens),
            "rag_top_k": self.get_config("rag_top_k", settings.rag_top_k),
            "rag_min_similarity": self.get_config("rag_min_similarity", settings.rag_min_similarity),
        }
    
    def get_document_processing_config(self) -> Dict[str, Any]:
        """
        Get document processing configuration with project overrides.
        
        Returns:
            Dict with document processing configuration:
            - max_file_size_mb: Maximum file size in MB
            - allowed_file_types: List of allowed file types
            - max_documents: Maximum number of documents (None for unlimited)
        """
        allowed_types_str = self.get_config("allowed_file_types", settings.allowed_file_types)
        if isinstance(allowed_types_str, str):
            allowed_types = [t.strip() for t in allowed_types_str.split(",")]
        else:
            allowed_types = allowed_types_str
        
        return {
            "max_file_size_mb": self.get_config("max_file_size_mb", settings.max_file_size_mb),
            "allowed_file_types": allowed_types,
            "max_documents": self.get_config("max_documents", None),
        }
    
    def get_all_config(self) -> Dict[str, Any]:
        """
        Get all configuration with project overrides.
        
        Returns:
            Dict with all configuration merged
        """
        return {
            **self.get_chunking_config(),
            **self.get_embedding_config(),
            **self.get_generation_config(),
            **self.get_document_processing_config(),
        }
    
    def validate_config(self) -> Dict[str, Any]:
        """
        Validate project configuration.
        
        Checks that all required configuration values are present
        and have valid values.
        
        Returns:
            Dict with validation results:
            - valid: Boolean indicating if config is valid
            - errors: List of validation errors
        """
        errors = []
        
        # Validate chunking config
        chunk_size = self.get_config("chunk_size", settings.default_chunk_size)
        if not isinstance(chunk_size, int) or chunk_size <= 0:
            errors.append(f"Invalid chunk_size: {chunk_size} (must be positive integer)")
        
        chunk_overlap = self.get_config("chunk_overlap", settings.default_chunk_overlap)
        if not isinstance(chunk_overlap, int) or chunk_overlap < 0:
            errors.append(f"Invalid chunk_overlap: {chunk_overlap} (must be non-negative integer)")
        
        if chunk_overlap >= chunk_size:
            errors.append(f"chunk_overlap ({chunk_overlap}) must be less than chunk_size ({chunk_size})")
        
        # Validate embedding config
        embedding_model = self.get_config("embedding_model", settings.embedding_model)
        if not embedding_model:
            errors.append("embedding_model is required")
        
        # Validate generation config
        rag_top_k = self.get_config("rag_top_k", settings.rag_top_k)
        if not isinstance(rag_top_k, int) or rag_top_k <= 0:
            errors.append(f"Invalid rag_top_k: {rag_top_k} (must be positive integer)")
        
        rag_min_similarity = self.get_config("rag_min_similarity", settings.rag_min_similarity)
        if not isinstance(rag_min_similarity, (int, float)) or not (0 <= rag_min_similarity <= 1):
            errors.append(f"Invalid rag_min_similarity: {rag_min_similarity} (must be between 0 and 1)")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
        }


def get_project_config_service(project: Optional[Project] = None) -> ProjectConfigService:
    """
    Factory function to get ProjectConfigService instance.
    
    Args:
        project: Optional project to load configuration from
    
    Returns:
        ProjectConfigService: Configuration service instance
    """
    return ProjectConfigService(project)
