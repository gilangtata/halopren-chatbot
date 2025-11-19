"""
Repository for project database operations.

Provides CRUD operations for projects with proper error handling.
"""

from typing import Dict, Any, List, Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.utils.slug import generate_slug, generate_unique_slug


class ProjectRepository:
    """
    Repository for project database operations.
    
    Handles all database interactions for projects including
    creation, retrieval, updates, and deletion.
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.
        
        Args:
            session: Async database session
        """
        self.session = session
    
    async def create(self, project_data: Dict[str, Any]) -> Project:
        """
        Create a new project.
        
        Automatically generates a unique slug if not provided.
        
        Args:
            project_data: Dictionary containing project fields
                Required: name
                Optional: slug, description, config, is_active
        
        Returns:
            Project: Created project
        
        Raises:
            ValueError: If required fields are missing
        """
        if "name" not in project_data:
            raise ValueError("Project name is required")
        
        # Generate slug if not provided
        if "slug" not in project_data or not project_data["slug"]:
            # Get existing slugs to ensure uniqueness
            existing_slugs = await self._get_all_slugs()
            project_data["slug"] = generate_unique_slug(
                project_data["name"],
                existing_slugs
            )
        
        # Set defaults
        if "config" not in project_data:
            project_data["config"] = {}
        if "is_active" not in project_data:
            project_data["is_active"] = True
        
        # Create project
        project = Project(**project_data)
        self.session.add(project)
        await self.session.flush()
        
        return project
    
    async def get_by_id(self, project_id: int) -> Optional[Project]:
        """
        Get a project by ID.
        
        Args:
            project_id: Project ID
        
        Returns:
            Optional[Project]: The project if found, None otherwise
        """
        result = await self.session.execute(
            select(Project).where(Project.id == project_id)
        )
        return result.scalar_one_or_none()
    
    async def get_by_slug(self, slug: str) -> Optional[Project]:
        """
        Get a project by slug.
        
        Args:
            slug: Project slug
        
        Returns:
            Optional[Project]: The project if found, None otherwise
        """
        result = await self.session.execute(
            select(Project).where(Project.slug == slug)
        )
        return result.scalar_one_or_none()
    
    async def get_by_name(self, name: str) -> Optional[Project]:
        """
        Get a project by name.
        
        Args:
            name: Project name
        
        Returns:
            Optional[Project]: The project if found, None otherwise
        """
        result = await self.session.execute(
            select(Project).where(Project.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_all(
        self,
        include_inactive: bool = False,
        limit: Optional[int] = None,
        offset: Optional[int] = None
    ) -> List[Project]:
        """
        List all projects with pagination.
        
        Args:
            include_inactive: Whether to include inactive projects
            limit: Maximum number of projects to return
            offset: Number of projects to skip
        
        Returns:
            List[Project]: List of projects
        """
        query = select(Project)
        
        if not include_inactive:
            query = query.where(Project.is_active == True)
        
        query = query.order_by(Project.created_at.desc())
        
        if limit is not None:
            query = query.limit(limit)
        if offset is not None:
            query = query.offset(offset)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def count(self, include_inactive: bool = False) -> int:
        """
        Count total number of projects.
        
        Args:
            include_inactive: Whether to include inactive projects
        
        Returns:
            int: Total number of projects
        """
        query = select(func.count(Project.id))
        
        if not include_inactive:
            query = query.where(Project.is_active == True)
        
        result = await self.session.execute(query)
        return result.scalar() or 0
    
    async def update(
        self,
        project_id: int,
        update_data: Dict[str, Any]
    ) -> Optional[Project]:
        """
        Update a project.
        
        Args:
            project_id: Project ID
            update_data: Dictionary of fields to update
        
        Returns:
            Optional[Project]: Updated project if found, None otherwise
        """
        project = await self.get_by_id(project_id)
        if not project:
            return None
        
        # Update fields
        for key, value in update_data.items():
            if hasattr(project, key):
                setattr(project, key, value)
        
        await self.session.flush()
        return project
    
    async def update_config(
        self,
        project_id: int,
        config_updates: Dict[str, Any]
    ) -> Optional[Project]:
        """
        Update project configuration.
        
        Merges new config values with existing ones.
        
        Args:
            project_id: Project ID
            config_updates: Dictionary of config updates
        
        Returns:
            Optional[Project]: Updated project if found, None otherwise
        """
        project = await self.get_by_id(project_id)
        if not project:
            return None
        
        project.update_config(config_updates)
        await self.session.flush()
        return project
    
    async def delete(self, project_id: int) -> bool:
        """
        Delete a project.
        
        This will cascade delete all related records (API keys, documents, chunks).
        
        Args:
            project_id: Project ID
        
        Returns:
            bool: True if deleted, False if not found
        """
        project = await self.get_by_id(project_id)
        if not project:
            return False
        
        await self.session.delete(project)
        await self.session.flush()
        return True
    
    async def soft_delete(self, project_id: int) -> Optional[Project]:
        """
        Soft delete a project by setting is_active to False.
        
        Args:
            project_id: Project ID
        
        Returns:
            Optional[Project]: Updated project if found, None otherwise
        """
        return await self.update(project_id, {"is_active": False})
    
    async def _get_all_slugs(self) -> List[str]:
        """
        Get all existing project slugs.
        
        Used for slug uniqueness checking.
        
        Returns:
            List[str]: List of all project slugs
        """
        result = await self.session.execute(
            select(Project.slug)
        )
        return [slug for slug in result.scalars().all()]
