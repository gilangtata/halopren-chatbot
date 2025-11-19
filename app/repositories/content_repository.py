"""
Content Repository - NEW SCHEMA

Asynchronous repository for content operations using the NEW database schema.
Handles Content, Version, Source, and Feedback models.

Tables:
- contents: Main content table with denormalized current state
- versions: Full version history with prompts and RAG tracking
- sources: Normalized join table for RAG source chunks
- feedback: User feedback on specific versions
"""

import uuid
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime
from decimal import Decimal
from sqlalchemy import select, func, and_, or_, desc, asc, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models.content import (
    Content,
    Version,
    Source,
    Feedback,
    ContentType,
    ContentStatus,
    RagMode
)
from app.models.document import DocumentChunk
from app.schemas.content import (
    ContentCreate,
    ContentUpdate,
    VersionCreate,
    VersionUpdate,
    SourceCreate,
    FeedbackCreate,
    FeedbackUpdate,
    ContentFilterParams
)


class ContentRepository:
    """
    Repository for content operations using NEW schema.

    Encapsulates all database logic for content, versions, sources, and feedback.
    Handles database triggers and computed columns automatically.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ========================================================================
    # CONTENT CRUD OPERATIONS
    # ========================================================================

    async def create_content(
        self,
        data: ContentCreate,
        user_id: int
    ) -> Content:
        """
        Create a new content entry.

        Note: This creates only the parent content entry.
        Use create_version() to add the actual content with prompts.
        """
        content = Content(
            title=data.title,
            type=data.type,
            status=data.status,
            content="",  # Will be populated when first version is activated
            rag_mode=RagMode.NONE,
            source_count=0,
            content_metadata=data.metadata,  # Maps to 'metadata' column in DB
            llm_model=data.llm_model,
            llm_provider=data.llm_provider,
            temperature=data.temperature,
            user_id=user_id
        )

        self.db.add(content)
        await self.db.commit()
        await self.db.refresh(content)

        return content

    async def create_content_with_version(
        self,
        content_data: ContentCreate,
        version_data: VersionCreate,
        user_id: int
    ) -> Tuple[Content, Version]:
        """
        Create content and its first version in a single transaction.

        This is the recommended way to create new content.
        The version will be automatically activated and synced to content.
        """
        # Create content - use version data to satisfy check constraints
        # Database triggers will keep content table in sync with active version
        content = Content(
            title=content_data.title,
            type=content_data.type,
            status=content_data.status,
            content=version_data.content or "Generating...",  # Must not be empty due to check constraint
            rag_mode=version_data.rag_mode,  # Use version RAG mode
            source_count=version_data.source_count or 0,  # Use version source count
            content_metadata=content_data.metadata,  # Maps to 'metadata' column in DB
            user_id=user_id,
            llm_model=version_data.llm_model,
            llm_provider=version_data.llm_provider,
            temperature=version_data.temperature,
            input_tokens=version_data.input_tokens,
            output_tokens=version_data.output_tokens,
            generation_time_ms=version_data.generation_time_ms
        )

        self.db.add(content)
        await self.db.flush()  # Get content ID

        # Create first version
        version = Version(
            content_id=content.id,
            user_id=user_id,
            version_number=1,
            is_active=True,  # First version is active
            status=version_data.status,
            content=version_data.content,
            change_notes=version_data.change_notes,
            rag_mode=version_data.rag_mode,
            rag_config=version_data.rag_config,
            rag_failure_reason=version_data.rag_failure_reason,
            source_count=version_data.source_count,
            user_prompt=version_data.user_prompt,
            system_prompt=version_data.system_prompt,
            final_prompt=version_data.final_prompt,
            content_metadata=version_data.metadata,  # Maps to 'metadata' column in DB
            llm_model=version_data.llm_model,
            llm_provider=version_data.llm_provider,
            temperature=version_data.temperature,
            max_tokens=version_data.max_tokens,
            input_tokens=version_data.input_tokens,
            output_tokens=version_data.output_tokens,
            generation_time_ms=version_data.generation_time_ms
        )

        self.db.add(version)
        await self.db.commit()

        # Refresh to get trigger-calculated values
        await self.db.refresh(content)
        await self.db.refresh(version)

        return content, version

    async def get_content_by_id(
        self,
        content_id: uuid.UUID,
        load_versions: bool = False
    ) -> Optional[Content]:
        """Get content by ID with optional version loading."""
        query = select(Content).where(Content.id == content_id)

        if load_versions:
            query = query.options(selectinload(Content.versions))

        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_content_with_active_version(
        self,
        content_id: uuid.UUID
    ) -> Optional[Content]:
        """Get content with its active version and sources."""
        query = (
            select(Content)
            .options(
                selectinload(Content.versions).selectinload(Version.sources)
            )
            .where(Content.id == content_id)
        )

        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_contents_by_user(
        self,
        user_id: int,
        filters: Optional[ContentFilterParams] = None
    ) -> List[Content]:
        """
        List content by user with comprehensive filtering.

        Supports filtering by:
        - Content type
        - Status
        - RAG mode
        - Date range
        - Search query
        - Pagination
        - Sorting
        """
        query = select(Content).where(Content.user_id == user_id)

        # Apply filters
        if filters:
            if filters.type:
                query = query.where(Content.type == filters.type)

            if filters.status:
                query = query.where(Content.status == filters.status)

            if filters.rag_mode:
                query = query.where(Content.rag_mode == filters.rag_mode)

            if filters.created_after:
                query = query.where(Content.created_at >= filters.created_after)

            if filters.created_before:
                query = query.where(Content.created_at <= filters.created_before)

            if filters.search:
                search_pattern = f"%{filters.search}%"
                query = query.where(
                    or_(
                        Content.title.ilike(search_pattern),
                        Content.content.ilike(search_pattern)
                    )
                )

            # Sorting
            if filters.sort_by == "created_at":
                order_col = Content.created_at
            elif filters.sort_by == "updated_at":
                order_col = Content.updated_at
            elif filters.sort_by == "title":
                order_col = Content.title
            else:
                order_col = Content.created_at

            if filters.sort_order == "asc":
                query = query.order_by(asc(order_col))
            else:
                query = query.order_by(desc(order_col))

            # Pagination - calculate skip from page and page_size
            skip = (filters.page - 1) * filters.page_size
            query = query.offset(skip).limit(filters.page_size)
        else:
            # Default: recent first
            query = query.order_by(desc(Content.created_at)).limit(50)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def count_contents_by_user(
        self,
        user_id: int,
        filters: Optional[ContentFilterParams] = None
    ) -> int:
        """Count content matching filters."""
        query = select(func.count(Content.id)).where(Content.user_id == user_id)

        if filters:
            if filters.type:
                query = query.where(Content.type == filters.type)
            if filters.status:
                query = query.where(Content.status == filters.status)
            if filters.rag_mode:
                query = query.where(Content.rag_mode == filters.rag_mode)
            if filters.created_after:
                query = query.where(Content.created_at >= filters.created_after)
            if filters.created_before:
                query = query.where(Content.created_at <= filters.created_before)
            if filters.search:
                search_pattern = f"%{filters.search}%"
                query = query.where(
                    or_(
                        Content.title.ilike(search_pattern),
                        Content.content.ilike(search_pattern)
                    )
                )

        result = await self.db.execute(query)
        return result.scalar() or 0

    async def update_content(
        self,
        content_id: uuid.UUID,
        data: ContentUpdate
    ) -> Optional[Content]:
        """
        Update content metadata.

        Note: Content body is updated via versions.
        This only updates metadata fields like title, status, quality_score.
        """
        query = select(Content).where(Content.id == content_id)
        result = await self.db.execute(query)
        content = result.scalar_one_or_none()

        if not content:
            return None

        # Update only provided fields
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(content, field, value)

        await self.db.commit()
        await self.db.refresh(content)

        return content

    async def delete_content(self, content_id: uuid.UUID) -> bool:
        """
        Delete content and all its versions.

        Cascade delete will handle versions, sources, and feedback.
        """
        query = select(Content).where(Content.id == content_id)
        result = await self.db.execute(query)
        content = result.scalar_one_or_none()

        if not content:
            return False

        await self.db.delete(content)
        await self.db.commit()

        return True

    # ========================================================================
    # VERSION OPERATIONS
    # ========================================================================

    async def create_version(
        self,
        content_id: uuid.UUID,
        data: VersionCreate,
        user_id: int,
        activate: bool = True
    ) -> Version:
        """
        Create a new version for existing content.

        Args:
            content_id: Parent content ID
            data: Version data including prompts
            user_id: User creating the version
            activate: If True, activate this version (deactivates others)

        Note: Database trigger will auto-sync to content if activated.
        """
        # Get content to ensure it exists
        content = await self.get_content_by_id(content_id)
        if not content:
            raise ValueError(f"Content {content_id} not found")

        # Get next version number
        query = select(func.max(Version.version_number)).where(
            Version.content_id == content_id
        )
        result = await self.db.execute(query)
        max_version = result.scalar() or 0
        next_version = max_version + 1

        # Create version
        version = Version(
            content_id=content_id,
            user_id=user_id,
            version_number=next_version,
            is_active=activate,
            status=data.status,
            content=data.content,
            change_notes=data.change_notes,
            rag_mode=data.rag_mode,
            rag_config=data.rag_config,
            rag_failure_reason=data.rag_failure_reason,
            source_count=data.source_count,
            user_prompt=data.user_prompt,
            system_prompt=data.system_prompt,
            final_prompt=data.final_prompt,
            content_metadata=data.metadata,  # Maps to 'metadata' column in DB
            llm_model=data.llm_model,
            llm_provider=data.llm_provider,
            temperature=data.temperature,
            max_tokens=data.max_tokens,
            input_tokens=data.input_tokens,
            output_tokens=data.output_tokens,
            generation_time_ms=data.generation_time_ms
        )

        self.db.add(version)
        await self.db.commit()
        await self.db.refresh(version)

        # Trigger will handle:
        # 1. Deactivating other versions if this is active
        # 2. Syncing data to parent content
        # 3. Calculating estimated cost

        return version

    async def get_version_by_id(self, version_id: uuid.UUID) -> Optional[Version]:
        """Get version by ID."""
        query = select(Version).where(Version.id == version_id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_version_with_sources(
        self,
        version_id: uuid.UUID
    ) -> Optional[Version]:
        """Get version with all RAG sources."""
        query = (
            select(Version)
            .options(
                selectinload(Version.sources).joinedload(Source.chunk)
            )
            .where(Version.id == version_id)
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_versions_by_content(
        self,
        content_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50
    ) -> List[Version]:
        """List all versions for a content."""
        query = (
            select(Version)
            .where(Version.content_id == content_id)
            .order_by(desc(Version.version_number))
            .offset(skip)
            .limit(limit)
        )

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_active_version(
        self,
        content_id: uuid.UUID
    ) -> Optional[Version]:
        """Get the currently active version for a content."""
        query = (
            select(Version)
            .where(
                and_(
                    Version.content_id == content_id,
                    Version.is_active == True
                )
            )
        )

        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def activate_version(
        self,
        version_id: uuid.UUID
    ) -> Optional[Version]:
        """
        Activate a specific version.

        Database trigger will:
        1. Deactivate all other versions for the same content
        2. Sync version data to parent content table

        Returns the activated version.
        """
        query = select(Version).where(Version.id == version_id)
        result = await self.db.execute(query)
        version = result.scalar_one_or_none()

        if not version:
            return None

        # Simply set is_active = True
        # Trigger handles everything else!
        version.is_active = True

        await self.db.commit()
        await self.db.refresh(version)

        return version

    async def update_version(
        self,
        version_id: uuid.UUID,
        data: VersionUpdate
    ) -> Optional[Version]:
        """Update version metadata (not content body)."""
        query = select(Version).where(Version.id == version_id)
        result = await self.db.execute(query)
        version = result.scalar_one_or_none()

        if not version:
            return None

        # Update only provided fields
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(version, field, value)

        await self.db.commit()
        await self.db.refresh(version)

        return version

    # ========================================================================
    # SOURCE OPERATIONS (RAG Tracking)
    # ========================================================================

    async def add_sources_to_version(
        self,
        version_id: uuid.UUID,
        sources: List[SourceCreate]
    ) -> List[Source]:
        """
        Add multiple RAG sources to a version.

        Links document chunks to a version with relevance tracking.
        """
        # Verify version exists
        version = await self.get_version_by_id(version_id)
        if not version:
            raise ValueError(f"Version {version_id} not found")

        created_sources = []

        for source_data in sources:
            source = Source(
                version_id=version_id,
                chunk_id=source_data.chunk_id,
                relevance_score=source_data.relevance_score,
                rank_position=source_data.rank_position,
                usage_count=source_data.usage_count,
                source_metadata=source_data.metadata  # Maps to 'metadata' column in DB
            )
            self.db.add(source)
            created_sources.append(source)

        await self.db.commit()

        # Refresh all sources
        for source in created_sources:
            await self.db.refresh(source)

        return created_sources

    async def add_source_to_version(
        self,
        version_id: uuid.UUID,
        source_data: SourceCreate
    ) -> Source:
        """Add a single RAG source to a version."""
        sources = await self.add_sources_to_version(version_id, [source_data])
        return sources[0]

    async def get_version_sources(
        self,
        version_id: uuid.UUID,
        skip: int = 0,
        limit: int = 100
    ) -> List[Source]:
        """
        Get all RAG sources for a version with chunk details.

        Ordered by relevance score (highest first).
        """
        query = (
            select(Source)
            .options(joinedload(Source.chunk))
            .where(Source.version_id == version_id)
            .order_by(desc(Source.relevance_score))
            .offset(skip)
            .limit(limit)
        )

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def increment_source_usage(
        self,
        version_id: uuid.UUID,
        chunk_id: int
    ) -> Optional[Source]:
        """Increment usage count for a source."""
        query = select(Source).where(
            and_(
                Source.version_id == version_id,
                Source.chunk_id == chunk_id
            )
        )
        result = await self.db.execute(query)
        source = result.scalar_one_or_none()

        if not source:
            return None

        source.usage_count += 1
        await self.db.commit()
        await self.db.refresh(source)

        return source

    # ========================================================================
    # FEEDBACK OPERATIONS
    # ========================================================================

    async def add_feedback(
        self,
        version_id: uuid.UUID,
        data: FeedbackCreate,
        user_id: int
    ) -> Feedback:
        """Add user feedback to a version."""
        # Verify version exists
        version = await self.get_version_by_id(version_id)
        if not version:
            raise ValueError(f"Version {version_id} not found")

        feedback = Feedback(
            version_id=version_id,
            user_id=user_id,
            is_helpful=data.is_helpful,
            rating=data.rating,
            comment=data.comment,
            content_metadata=data.metadata  # Maps to 'metadata' column in DB
        )

        self.db.add(feedback)
        await self.db.commit()
        await self.db.refresh(feedback)

        return feedback

    async def get_feedback_by_id(
        self,
        feedback_id: uuid.UUID
    ) -> Optional[Feedback]:
        """Get feedback by ID."""
        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_version_feedback(
        self,
        version_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50
    ) -> List[Feedback]:
        """List all feedback for a version."""
        query = (
            select(Feedback)
            .where(Feedback.version_id == version_id)
            .order_by(desc(Feedback.created_at))
            .offset(skip)
            .limit(limit)
        )

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def update_feedback(
        self,
        feedback_id: uuid.UUID,
        data: FeedbackUpdate
    ) -> Optional[Feedback]:
        """Update feedback."""
        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(feedback, field, value)

        await self.db.commit()
        await self.db.refresh(feedback)

        return feedback

    async def delete_feedback(self, feedback_id: uuid.UUID) -> bool:
        """Delete feedback."""
        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            return False

        await self.db.delete(feedback)
        await self.db.commit()

        return True

    async def get_version_feedback_stats(
        self,
        version_id: uuid.UUID
    ) -> Dict[str, Any]:
        """Get aggregated feedback statistics for a version."""
        query = (
            select(
                func.count(Feedback.id).label('total_feedback'),
                func.count(func.nullif(Feedback.is_helpful, False)).label('helpful_count'),
                func.count(func.nullif(Feedback.is_helpful, True)).label('not_helpful_count'),
                func.avg(Feedback.rating).label('avg_rating'),
                func.count(Feedback.rating).label('rating_count')
            )
            .where(Feedback.version_id == version_id)
        )

        result = await self.db.execute(query)
        row = result.one()

        return {
            'total_feedback': row.total_feedback or 0,
            'helpful_count': row.helpful_count or 0,
            'not_helpful_count': row.not_helpful_count or 0,
            'avg_rating': float(row.avg_rating) if row.avg_rating else None,
            'rating_count': row.rating_count or 0
        }

    # ========================================================================
    # ANALYTICS & STATISTICS
    # ========================================================================

    async def get_user_statistics(self, user_id: int) -> Dict[str, Any]:
        """
        Get comprehensive content statistics for a user.

        Uses materialized view if available, falls back to direct queries.
        """
        # Total contents
        total_query = select(func.count(Content.id)).where(Content.user_id == user_id)
        total_result = await self.db.execute(total_query)
        total_contents = total_result.scalar() or 0

        # By type
        type_query = (
            select(
                Content.type,
                func.count(Content.id).label('count')
            )
            .where(Content.user_id == user_id)
            .group_by(Content.type)
        )
        type_result = await self.db.execute(type_query)
        by_type = {row.type: row.count for row in type_result}

        # By status
        status_query = (
            select(
                Content.status,
                func.count(Content.id).label('count')
            )
            .where(Content.user_id == user_id)
            .group_by(Content.status)
        )
        status_result = await self.db.execute(status_query)
        by_status = {row.status: row.count for row in status_result}

        # RAG statistics
        rag_query = (
            select(
                Content.rag_mode,
                func.count(Content.id).label('count')
            )
            .where(Content.user_id == user_id)
            .group_by(Content.rag_mode)
        )
        rag_result = await self.db.execute(rag_query)
        by_rag_mode = {row.rag_mode: row.count for row in rag_result}

        # Token usage
        token_query = (
            select(
                func.sum(Content.input_tokens).label('total_input'),
                func.sum(Content.output_tokens).label('total_output'),
                func.sum(Content.total_tokens).label('total_tokens')
            )
            .where(Content.user_id == user_id)
        )
        token_result = await self.db.execute(token_query)
        token_row = token_result.one()

        return {
            'total_contents': total_contents,
            'by_type': by_type,
            'by_status': by_status,
            'by_rag_mode': by_rag_mode,
            'token_usage': {
                'total_input_tokens': token_row.total_input or 0,
                'total_output_tokens': token_row.total_output or 0,
                'total_tokens': token_row.total_tokens or 0
            }
        }

    async def get_rag_performance_stats(
        self,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Get RAG performance statistics."""
        query = select(Content)

        if user_id:
            query = query.where(Content.user_id == user_id)

        # Success/failure rates
        stats_query = (
            select(
                func.count(Content.id).label('total'),
                func.count(func.nullif(Content.rag_mode, RagMode.NONE)).label('rag_used'),
                func.count(
                    func.nullif(Content.rag_mode, RagMode.SUCCESS)
                ).label('rag_success'),
                func.avg(Content.source_count).label('avg_sources'),
                func.avg(Content.generation_time_ms).label('avg_time')
            )
        )

        if user_id:
            stats_query = stats_query.where(Content.user_id == user_id)

        result = await self.db.execute(stats_query)
        row = result.one()

        total = row.total or 0
        rag_used = row.rag_used or 0
        rag_success = row.rag_success or 0

        return {
            'total_generations': total,
            'rag_used_count': rag_used,
            'rag_success_count': rag_success,
            'rag_success_rate': rag_success / rag_used if rag_used > 0 else 0,
            'avg_sources_per_generation': float(row.avg_sources) if row.avg_sources else 0,
            'avg_generation_time_ms': float(row.avg_time) if row.avg_time else 0
        }

    async def refresh_materialized_views(self) -> None:
        """
        Refresh all materialized views for analytics.

        Should be called periodically (e.g., via scheduled task).
        """
        views = [
            'mv_user_stats',
            'mv_rag_analytics',
            'mv_token_usage_summary'
        ]

        for view in views:
            await self.db.execute(
                text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view}")
            )

        await self.db.commit()
