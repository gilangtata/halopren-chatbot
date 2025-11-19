"""
Content History Repository

Asynchronous repository for content history operations.
"""

import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy import select, func, and_, or_, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.content_history import (
    ContentHistory,
    ContentVersion,
    ContentFeedback,
    GenerationSource
)
from app.schemas.content_history import (
    ContentHistoryCreate,
    ContentHistoryUpdate,
    ContentVersionCreate,
    ContentVersionUpdate,
    ContentFeedbackCreate,
    ContentFeedbackUpdate,
    GenerationSourceCreate,
    GenerationSourceUpdate,
    ContentType,
    ContentStatus
)


class ContentHistoryRepository:
    """
    Repository for content history operations.

    Encapsulates all database logic for content history with async operations.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_generation(
        self,
        data: ContentHistoryCreate,
        user_id: int
    ) -> ContentHistory:
        """Create a new content generation."""
        # Generate UUID
        generation_id = str(uuid.uuid4())

        # Create the generation
        generation = ContentHistory(
            id=generation_id,
            title=data.title,
            content_type=data.content_type,
            status=data.status,
            content=data.content,
            metadata=data.metadata,
            source_document_ids=data.source_document_ids,
            source_chunk_ids=data.source_chunk_ids,
            llm_model=data.llm_model,
            llm_provider=data.llm_provider,
            temperature=data.temperature,
            max_tokens=data.max_tokens,
            total_tokens=data.total_tokens,
            generation_time_ms=data.generation_time_ms,
            quality_score=data.quality_score,
            user_id=user_id
        )

        self.db.add(generation)
        await self.db.commit()
        await self.db.refresh(generation)

        return generation

    async def get_generation_by_id(self, generation_id: str) -> Optional[ContentHistory]:
        """Get a content generation by ID."""
        query = select(ContentHistory).where(ContentHistory.id == generation_id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_generation_with_versions(
        self,
        generation_id: str
    ) -> Optional[ContentHistory]:
        """Get a content generation with all its versions."""
        query = (
            select(ContentHistory)
            .options(selectinload(ContentHistory.versions))
            .where(ContentHistory.id == generation_id)
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_generations_by_user(
        self,
        user_id: int,
        skip: int = 0,
        limit: int = 50,
        content_type: Optional[ContentType] = None,
        status: Optional[ContentStatus] = None,
        search: Optional[str] = None
    ) -> List[ContentHistory]:
        """List content generations by user with optional filters."""
        query = select(ContentHistory).where(ContentHistory.user_id == user_id)

        # Apply filters
        if content_type:
            query = query.where(ContentHistory.content_type == content_type)
        if status:
            query = query.where(ContentHistory.status == status)
        if search:
            query = query.where(
                or_(
                    ContentHistory.title.ilike(f"%{search}%"),
                    ContentHistory.content.ilike(f"%{search}%")
                )
            )

        # Add ordering and pagination
        query = query.order_by(desc(ContentHistory.created_at))
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def count_generations_by_user(
        self,
        user_id: int,
        content_type: Optional[ContentType] = None,
        status: Optional[ContentStatus] = None,
        search: Optional[str] = None
    ) -> int:
        """Count content generations by user with optional filters."""
        query = select(func.count(ContentHistory.id)).where(ContentHistory.user_id == user_id)

        # Apply filters
        if content_type:
            query = query.where(ContentHistory.content_type == content_type)
        if status:
            query = query.where(ContentHistory.status == status)
        if search:
            query = query.where(
                or_(
                    ContentHistory.title.ilike(f"%{search}%"),
                    ContentHistory.content.ilike(f"%{search}%")
                )
            )

        result = await self.db.execute(query)
        return result.scalar()

    async def update_generation(
        self,
        generation_id: str,
        data: ContentHistoryUpdate
    ) -> Optional[ContentHistory]:
        """Update a content generation."""
        query = select(ContentHistory).where(ContentHistory.id == generation_id)
        result = await self.db.execute(query)
        generation = result.scalar_one_or_none()

        if not generation:
            return None

        # Update fields
        update_data = data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(generation, field, value)

        generation.updated_at = datetime.utcnow()

        await self.db.commit()
        await self.db.refresh(generation)

        return generation

    async def delete_generation(self, generation_id: str) -> bool:
        """Delete a content generation and its versions."""
        query = select(ContentHistory).where(ContentHistory.id == generation_id)
        result = await self.db.execute(query)
        generation = result.scalar_one_or_none()

        if not generation:
            return False

        await self.db.delete(generation)
        await self.db.commit()

        return True

    async def add_version_to_generation(
        self,
        generation_id: str,
        data: ContentVersionCreate,
        user_id: int,
        version_number: Optional[int] = None
    ) -> ContentVersion:
        """Add a new version to a content generation."""
        # Get the generation
        generation = await self.get_generation_by_id(generation_id)
        if not generation:
            raise ValueError(f"Generation {generation_id} not found")

        # Determine version number
        if version_number is None:
            query = select(func.max(ContentVersion.version_number)).where(
                ContentVersion.content_id == generation_id
            )
            result = await self.db.execute(query)
            max_version = result.scalar() or 0
            version_number = max_version + 1

        version_id = str(uuid.uuid4())

        # Deactivate current version if any
        current_versions = (
            select(ContentVersion)
            .where(
                and_(
                    ContentVersion.content_id == generation_id,
                    ContentVersion.is_active == 1
                )
            )
        )
        current_versions_result = await self.db.execute(current_versions)
        current_active_versions = current_versions_result.scalars().all()

        for current_version in current_active_versions:
            current_version.is_active = 0
            current_version.updated_at = datetime.utcnow()

        # Create new version
        version = ContentVersion(
            id=version_id,
            content_id=generation_id,
            version_number=version_number,
            is_active=1,
            status=data.status,
            content=data.content,
            version_metadata=data.metadata,
            change_notes=data.change_notes,
            llm_model=data.llm_model,
            llm_provider=data.llm_provider,
            temperature=data.temperature,
            total_tokens=data.total_tokens,
            generation_time_ms=data.generation_time_ms,
            user_id=user_id
        )

        self.db.add(version)
        await self.db.commit()
        await self.db.refresh(version)

        return version

    async def get_version_by_id(self, version_id: str) -> Optional[ContentVersion]:
        """Get a content version by ID."""
        query = select(ContentVersion).where(ContentVersion.id == version_id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_version_with_relations(self, version_id: str) -> Optional[ContentVersion]:
        """Get a content version with all relations."""
        query = (
            select(ContentVersion)
            .options(
                selectinload(ContentVersion.content),
                selectinload(ContentVersion.feedback),
                selectinload(ContentVersion.generation_sources)
            )
            .where(ContentVersion.id == version_id)
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def update_version_status(
        self,
        version_id: str,
        status: ContentStatus
    ) -> Optional[ContentVersion]:
        """Update a content version's status."""
        query = select(ContentVersion).where(ContentVersion.id == version_id)
        result = await self.db.execute(query)
        version = result.scalar_one_or_none()

        if not version:
            return None

        version.status = status
        version.updated_at = datetime.utcnow()

        await self.db.commit()
        await self.db.refresh(version)

        return version

    async def add_feedback_to_version(
        self,
        version_id: str,
        data: ContentFeedbackCreate,
        user_id: int
    ) -> ContentFeedback:
        """Add feedback to a content version."""
        feedback_id = str(uuid.uuid4())

        feedback = ContentFeedback(
            id=feedback_id,
            version_id=version_id,
            user_id=user_id,
            is_correct=data.is_correct,
            comment=data.comment,
            feedback_metadata=data.feedback_metadata
        )

        self.db.add(feedback)
        await self.db.commit()
        await self.db.refresh(feedback)

        return feedback

    async def get_version_feedback(
        self,
        version_id: str,
        user_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[ContentFeedback]:
        """Get feedback for a content version."""
        query = select(ContentFeedback).where(ContentFeedback.version_id == version_id)

        if user_id:
            query = query.where(ContentFeedback.user_id == user_id)

        query = query.order_by(desc(ContentFeedback.created_at))
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def add_source_to_version(
        self,
        version_id: str,
        source_chunk_id: int,
        data: GenerationSourceCreate
    ) -> GenerationSource:
        """Add a source to a content version."""
        source = GenerationSource(
            version_id=version_id,
            source_chunk_id=source_chunk_id,
            relevance_score=data.relevance_score,
            usage_count=data.usage_count,
            metadata=data.metadata
        )

        self.db.add(source)
        await self.db.commit()
        await self.db.refresh(source)

        return source

    async def get_version_sources(
        self,
        version_id: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[GenerationSource]:
        """Get sources for a content version."""
        query = select(GenerationSource).where(GenerationSource.version_id == version_id)
        query = query.order_by(desc(GenerationSource.relevance_score))
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def get_user_content_statistics(self, user_id: int) -> Dict[str, Any]:
        """Get content statistics for a user."""
        # Total generations
        total_query = select(func.count(ContentHistory.id)).where(
            ContentHistory.user_id == user_id
        )
        total_result = await self.db.execute(total_query)
        total_generations = total_result.scalar()

        # Generations by type
        type_query = (
            select(
                ContentHistory.content_type,
                func.count(ContentHistory.id).label('count')
            )
            .where(ContentHistory.user_id == user_id)
            .group_by(ContentHistory.content_type)
        )
        type_result = await self.db.execute(type_query)
        # Convert database enum values to ContentType enum objects
        by_type = {}
        for row in type_result:
            # Map the database value to the enum constant
            try:
                # row.content_type is a string like "bahan-ajar", convert to enum
                content_type_enum = ContentType(row.content_type)
                by_type[content_type_enum] = row.count
            except ValueError:
                # If the value doesn't match any enum, skip it
                continue

        # Generations by status
        status_query = (
            select(
                ContentHistory.status,
                func.count(ContentHistory.id).label('count')
            )
            .where(ContentHistory.user_id == user_id)
            .group_by(ContentHistory.status)
        )
        status_result = await self.db.execute(status_query)
        # Convert database enum values to ContentStatus enum objects
        by_status = {}
        for row in status_result:
            try:
                # row.status is a string like "draft", convert to enum
                status_enum = ContentStatus(row.status)
                by_status[status_enum] = row.count
            except ValueError:
                # If the value doesn't match any enum, skip it
                continue

        return {
            'total_generations': total_generations,
            'by_content_type': by_type,
            'by_status': by_status
        }