"""
Repository for API key database operations.

Provides CRUD operations for API keys with proper error handling.
"""

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_key import APIKey


class APIKeyRepository:
    """
    Repository for API key database operations.
    
    Handles all database interactions for API keys including
    creation, retrieval, updates, and deletion.
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.
        
        Args:
            session: Async database session
        """
        self.session = session
    
    async def create(
        self,
        project_id: int,
        key_hash: str,
        key_prefix: str,
        name: str,
        description: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        rate_limit_override: Optional[int] = None,
        metadata: Optional[dict] = None,
    ) -> APIKey:
        """
        Create a new API key.
        
        Args:
            project_id: ID of the project this key belongs to
            key_hash: Bcrypt hash of the full API key
            key_prefix: First 12 characters of the key
            name: Human-readable name
            description: Optional description
            expires_at: Optional expiration timestamp
            rate_limit_override: Optional custom rate limit
            metadata: Optional JSON metadata
        
        Returns:
            APIKey: The created API key
        """
        api_key = APIKey(
            project_id=project_id,
            key_hash=key_hash,
            key_prefix=key_prefix,
            name=name,
            description=description,
            expires_at=expires_at,
            rate_limit_override=rate_limit_override,
            extra_metadata=metadata or {},
            is_active=True,
        )
        
        self.session.add(api_key)
        await self.session.flush()
        await self.session.refresh(api_key)
        
        return api_key
    
    async def get_by_id(self, api_key_id: int) -> Optional[APIKey]:
        """
        Get an API key by ID.
        
        Args:
            api_key_id: API key ID
        
        Returns:
            Optional[APIKey]: The API key if found, None otherwise
        """
        result = await self.session.execute(
            select(APIKey).where(APIKey.id == api_key_id)
        )
        return result.scalar_one_or_none()
    
    async def get_by_prefix(self, key_prefix: str) -> Optional[APIKey]:
        """
        Get an API key by prefix.
        
        Args:
            key_prefix: Key prefix (first 12 characters)
        
        Returns:
            Optional[APIKey]: The API key if found, None otherwise
        """
        result = await self.session.execute(
            select(APIKey)
            .where(APIKey.key_prefix == key_prefix)
            .where(APIKey.is_active == True)
        )
        return result.scalar_one_or_none()
    
    async def list_by_project(
        self,
        project_id: int,
        include_inactive: bool = False
    ) -> List[APIKey]:
        """
        List all API keys for a project.
        
        Args:
            project_id: Project ID
            include_inactive: Whether to include inactive keys
        
        Returns:
            List[APIKey]: List of API keys
        """
        query = select(APIKey).where(APIKey.project_id == project_id)
        
        if not include_inactive:
            query = query.where(APIKey.is_active == True)
        
        query = query.order_by(APIKey.created_at.desc())
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def update(
        self,
        api_key: APIKey,
        name: Optional[str] = None,
        description: Optional[str] = None,
        is_active: Optional[bool] = None,
        rate_limit_override: Optional[int] = None,
        metadata: Optional[dict] = None,
    ) -> APIKey:
        """
        Update an API key.
        
        Args:
            api_key: The API key to update
            name: New name (optional)
            description: New description (optional)
            is_active: New active status (optional)
            rate_limit_override: New rate limit (optional)
            metadata: New metadata (optional)
        
        Returns:
            APIKey: The updated API key
        """
        if name is not None:
            api_key.name = name
        
        if description is not None:
            api_key.description = description
        
        if is_active is not None:
            api_key.is_active = is_active
        
        if rate_limit_override is not None:
            api_key.rate_limit_override = rate_limit_override
        
        if metadata is not None:
            api_key.extra_metadata = metadata
        
        await self.session.flush()
        await self.session.refresh(api_key)
        
        return api_key
    
    async def delete(self, api_key: APIKey) -> None:
        """
        Delete an API key.
        
        Args:
            api_key: The API key to delete
        """
        await self.session.delete(api_key)
        await self.session.flush()
    
    async def revoke(self, api_key: APIKey) -> APIKey:
        """
        Revoke an API key (soft delete by setting is_active=False).
        
        Args:
            api_key: The API key to revoke
        
        Returns:
            APIKey: The revoked API key
        """
        api_key.is_active = False
        await self.session.flush()
        await self.session.refresh(api_key)
        return api_key
    
    async def update_last_used(self, api_key: APIKey) -> None:
        """
        Update the last_used_at timestamp.

        Args:
            api_key: The API key to update
        """
        api_key.last_used_at = datetime.now(timezone.utc)
        await self.session.flush()
