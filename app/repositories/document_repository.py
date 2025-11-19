"""
Document Repository

Optimized data access layer for documents and chunks with bulk operations.
"""

import logging
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime

from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload
import numpy as np

from app.models.document import Document, DocumentChunk, DocumentStatus, ProcessingJob

logger = logging.getLogger(__name__)


class DocumentRepository:
    """
    Repository for document database operations.

    Provides optimized methods for document CRUD and queries.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.

        Args:
            session: SQLAlchemy async session
        """
        self.session = session
        self.logger = logging.getLogger(f"{__name__}.DocumentRepository")

    async def create(self, document_data: Dict[str, Any]) -> Document:
        """
        Create a new document.

        Args:
            document_data: Document fields

        Returns:
            Created Document instance
        """
        document = Document(**document_data)
        self.session.add(document)
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def get_by_id(self, document_id: int, with_chunks: bool = False) -> Optional[Document]:
        """
        Get document by ID.

        Args:
            document_id: Document ID
            with_chunks: Include chunks in result

        Returns:
            Document instance or None
        """
        query = select(Document).where(Document.id == document_id)

        if with_chunks:
            query = query.options(selectinload(Document.chunks))

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        status: Optional[DocumentStatus] = None,
        project_id: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Document]:
        """
        Get all documents with optional filtering.

        Args:
            status: Filter by status
            project_id: Filter by project ID
            limit: Maximum results
            offset: Result offset for pagination

        Returns:
            List of Document instances
        """
        query = select(Document).order_by(Document.created_at.desc())

        if status:
            query = query.where(Document.status == status)
        
        if project_id is not None:
            query = query.where(Document.project_id == project_id)

        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_by_user(
        self,
        user_id: int,
        status: Optional[DocumentStatus] = None,
        project_id: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Document]:
        """
        Get documents for a specific user with optional filtering.

        Args:
            user_id: User ID to filter by
            status: Optional status filter
            project_id: Optional project ID filter
            limit: Maximum results
            offset: Result offset for pagination

        Returns:
            List of Document instances
        """
        query = select(Document).where(Document.user_id == user_id).order_by(Document.created_at.desc())

        if status:
            query = query.where(Document.status == status)
        
        if project_id is not None:
            query = query.where(Document.project_id == project_id)

        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_by_project(
        self,
        project_id: int,
        status: Optional[DocumentStatus] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Document]:
        """
        Get documents for a specific project with optional filtering.

        Args:
            project_id: Project ID to filter by
            status: Optional status filter
            limit: Maximum results
            offset: Result offset for pagination

        Returns:
            List of Document instances
        """
        query = select(Document).where(Document.project_id == project_id).order_by(Document.created_at.desc())

        if status:
            query = query.where(Document.status == status)

        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def update_status(
        self,
        document_id: int,
        status: DocumentStatus,
        error: Optional[str] = None
    ) -> Optional[Document]:
        """
        Update document processing status.

        Args:
            document_id: Document ID
            status: New status
            error: Error message if status is FAILED

        Returns:
            Updated Document instance
        """
        updates = {
            "status": status,
            "updated_at": datetime.utcnow()
        }

        if status == DocumentStatus.processing:
            updates["processing_started_at"] = datetime.utcnow()
        elif status in [DocumentStatus.completed, DocumentStatus.failed]:
            updates["processing_completed_at"] = datetime.utcnow()

        if error:
            updates["processing_error"] = error

        stmt = (
            update(Document)
            .where(Document.id == document_id)
            .values(**updates)
            .returning(Document)
        )

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def update_statistics(
        self,
        document_id: int,
        page_count: Optional[int] = None,
        char_count: Optional[int] = None,
        token_count: Optional[int] = None,
        chunk_count: Optional[int] = None
    ) -> Optional[Document]:
        """
        Update document statistics.

        Args:
            document_id: Document ID
            page_count: Number of pages
            char_count: Number of characters
            token_count: Number of tokens
            chunk_count: Number of chunks

        Returns:
            Updated Document instance
        """
        updates = {"updated_at": datetime.utcnow()}

        if page_count is not None:
            updates["page_count"] = page_count
        if char_count is not None:
            updates["char_count"] = char_count
        if token_count is not None:
            updates["token_count"] = token_count
        if chunk_count is not None:
            updates["chunk_count"] = chunk_count

        stmt = (
            update(Document)
            .where(Document.id == document_id)
            .values(**updates)
            .returning(Document)
        )

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def delete(self, document_id: int) -> bool:
        """
        Delete a document and all its chunks.

        Args:
            document_id: Document ID

        Returns:
            True if deleted, False if not found
        """
        stmt = delete(Document).where(Document.id == document_id)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def get_statistics(self) -> Dict[str, Any]:
        """
        Get overall document statistics.

        Returns:
            Dict with statistics
        """
        # Count by status
        status_counts = {}
        for status in DocumentStatus:
            count_query = select(func.count(Document.id)).where(Document.status == status)
            result = await self.session.execute(count_query)
            status_counts[status.value] = result.scalar()

        # Total statistics
        total_query = select(
            func.count(Document.id),
            func.sum(Document.page_count),
            func.sum(Document.char_count),
            func.sum(Document.chunk_count)
        )
        result = await self.session.execute(total_query)
        total_docs, total_pages, total_chars, total_chunks = result.one()

        return {
            "total_documents": total_docs or 0,
            "total_pages": total_pages or 0,
            "total_characters": total_chars or 0,
            "total_chunks": total_chunks or 0,
            "by_status": status_counts
        }


class ChunkRepository:
    """
    Repository for document chunk operations with bulk insert optimization.

    Provides optimized methods for chunk storage and vector similarity search.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.

        Args:
            session: SQLAlchemy async session
        """
        self.session = session
        self.logger = logging.getLogger(f"{__name__}.ChunkRepository")

    async def create(self, chunk_data: Dict[str, Any]) -> DocumentChunk:
        """
        Create a single chunk.

        Args:
            chunk_data: Chunk fields

        Returns:
            Created DocumentChunk instance
        """
        chunk = DocumentChunk(**chunk_data)
        self.session.add(chunk)
        await self.session.flush()
        await self.session.refresh(chunk)
        return chunk

    async def bulk_create(
        self,
        chunks_data: List[Dict[str, Any]],
        batch_size: int = 1000
    ) -> List[int]:
        """
        Bulk insert chunks with optimization.

        Uses PostgreSQL INSERT with RETURNING for efficient batch insertion.

        Args:
            chunks_data: List of chunk data dictionaries
            batch_size: Number of chunks per batch

        Returns:
            List of created chunk IDs
        """
        if not chunks_data:
            return []

        self.logger.info(f"Bulk inserting {len(chunks_data)} chunks in batches of {batch_size}")

        all_chunk_ids = []

        # Process in batches
        for i in range(0, len(chunks_data), batch_size):
            batch = chunks_data[i:i + batch_size]

            # Use PostgreSQL INSERT with RETURNING for efficiency
            stmt = insert(DocumentChunk).values(batch).returning(DocumentChunk.id)

            result = await self.session.execute(stmt)
            chunk_ids = [row[0] for row in result.fetchall()]
            all_chunk_ids.extend(chunk_ids)

            self.logger.debug(f"Inserted batch {i // batch_size + 1}: {len(chunk_ids)} chunks")

        await self.session.flush()
        self.logger.info(f"Successfully inserted {len(all_chunk_ids)} chunks")

        return all_chunk_ids

    async def bulk_update_embeddings(
        self,
        chunk_embeddings: List[Tuple[int, np.ndarray, str]],
        batch_size: int = 500
    ) -> int:
        """
        Bulk update chunk embeddings.

        Args:
            chunk_embeddings: List of (chunk_id, embedding, model_name) tuples
            batch_size: Number of updates per batch

        Returns:
            Number of chunks updated
        """
        if not chunk_embeddings:
            return 0

        self.logger.info(f"Bulk updating {len(chunk_embeddings)} chunk embeddings")

        total_updated = 0

        # Process in batches
        for i in range(0, len(chunk_embeddings), batch_size):
            batch = chunk_embeddings[i:i + batch_size]

            # Prepare update statements
            for chunk_id, embedding, model_name in batch:
                # Convert numpy array to list for pgvector
                embedding_list = embedding.tolist() if isinstance(embedding, np.ndarray) else embedding

                stmt = (
                    update(DocumentChunk)
                    .where(DocumentChunk.id == chunk_id)
                    .values(
                        embedding=embedding_list,
                        embedding_model=model_name,
                        updated_at=datetime.utcnow()
                    )
                )
                await self.session.execute(stmt)

            await self.session.flush()
            total_updated += len(batch)

            self.logger.debug(f"Updated batch {i // batch_size + 1}: {len(batch)} embeddings")

        self.logger.info(f"Successfully updated {total_updated} embeddings")
        return total_updated

    async def get_by_document(
        self,
        document_id: int,
        limit: Optional[int] = None
    ) -> List[DocumentChunk]:
        """
        Get all chunks for a document.

        Args:
            document_id: Document ID
            limit: Optional limit

        Returns:
            List of DocumentChunk instances
        """
        query = (
            select(DocumentChunk)
            .options(selectinload(DocumentChunk.document))
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )

        if limit:
            query = query.limit(limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def similarity_search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 10,
        document_id: Optional[int] = None,
        project_id: Optional[int] = None,
        threshold: float = 0.0
    ) -> List[Tuple[DocumentChunk, float]]:
        """
        Perform vector similarity search.

        Args:
            query_embedding: Query embedding vector
            top_k: Number of results to return
            document_id: Optional filter by document ID
            project_id: Optional filter by project ID
            threshold: Minimum similarity threshold

        Returns:
            List of (chunk, similarity_score) tuples
        """
        # Convert numpy array to list for pgvector
        embedding_list = query_embedding.tolist() if isinstance(query_embedding, np.ndarray) else query_embedding

        # Use pgvector cosine distance (1 - cosine similarity)
        # Cosine distance: lower is more similar
        distance_expr = DocumentChunk.embedding.cosine_distance(embedding_list)

        query = (
            select(DocumentChunk, (1 - distance_expr).label("similarity"))
            .options(selectinload(DocumentChunk.document))
            .where(DocumentChunk.embedding.isnot(None))
            .order_by(distance_expr)
            .limit(top_k)
        )

        if document_id:
            query = query.where(DocumentChunk.document_id == document_id)
        
        if project_id is not None:
            query = query.where(DocumentChunk.project_id == project_id)

        if threshold > 0:
            query = query.where((1 - distance_expr) >= threshold)

        result = await self.session.execute(query)
        return [(chunk, float(similarity)) for chunk, similarity in result.all()]

    async def find_similar_chunks(
        self,
        query_vector: np.ndarray,
        limit: int = 10,
        similarity_threshold: float = 0.7,
        document_id: Optional[int] = None,
        project_id: Optional[int] = None
    ) -> List[DocumentChunk]:
        """
        Find similar chunks using vector similarity.

        This method wraps similarity_search() and adds similarity_score attribute
        to chunks for compatibility with the retrieval service.

        Args:
            query_vector: Query embedding vector
            limit: Number of results to return
            similarity_threshold: Minimum similarity threshold
            document_id: Optional filter by document ID
            project_id: Optional filter by project ID

        Returns:
            List of DocumentChunk instances with similarity_score attribute
        """
        self.logger.debug(
            f"Finding similar chunks: limit={limit}, threshold={similarity_threshold}, "
            f"document_id={document_id}, project_id={project_id}"
        )

        # Use existing similarity_search method
        chunk_similarities = await self.similarity_search(
            query_embedding=query_vector,
            top_k=limit,
            document_id=document_id,
            project_id=project_id,
            threshold=similarity_threshold
        )

        # Convert to DocumentChunk objects with similarity_score attribute
        chunks = []
        for chunk, similarity in chunk_similarities:
            # Add similarity_score as a dynamic attribute
            chunk.similarity_score = similarity
            chunks.append(chunk)

        self.logger.info(f"Found {len(chunks)} similar chunks")
        return chunks

    async def get_chunks_by_document_id(
        self,
        document_id: int,
        limit: Optional[int] = None
    ) -> List[DocumentChunk]:
        """
        Get all chunks for a specific document.

        Args:
            document_id: Document ID
            limit: Optional limit

        Returns:
            List of DocumentChunk instances
        """
        return await self.get_by_document(document_id, limit)

    async def get_chunk_by_id(self, chunk_id: int) -> Optional[DocumentChunk]:
        """
        Get a specific chunk by ID.

        Args:
            chunk_id: Chunk ID

        Returns:
            DocumentChunk instance or None
        """
        query = select(DocumentChunk).options(selectinload(DocumentChunk.document)).where(DocumentChunk.id == chunk_id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def delete_by_document(self, document_id: int) -> int:
        """
        Delete all chunks for a document.

        Args:
            document_id: Document ID

        Returns:
            Number of chunks deleted
        """
        stmt = delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount


class ProcessingJobRepository:
    """Repository for processing job tracking."""

    def __init__(self, session: AsyncSession):
        """Initialize repository with database session."""
        self.session = session
        self.logger = logging.getLogger(f"{__name__}.ProcessingJobRepository")

    async def create(self, job_data: Dict[str, Any]) -> ProcessingJob:
        """Create a new processing job."""
        job = ProcessingJob(**job_data)
        self.session.add(job)
        await self.session.flush()
        await self.session.refresh(job)
        return job

    async def get_by_job_id(self, job_id: str) -> Optional[ProcessingJob]:
        """Get job by Celery job ID."""
        query = select(ProcessingJob).where(ProcessingJob.job_id == job_id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_document(self, document_id: int) -> List[ProcessingJob]:
        """Get all jobs for a document."""
        query = (
            select(ProcessingJob)
            .where(ProcessingJob.document_id == document_id)
            .order_by(ProcessingJob.created_at.desc())
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def update_progress(
        self,
        job_id: str,
        status: str,
        progress_percent: float,
        message: Optional[str] = None
    ) -> Optional[ProcessingJob]:
        """Update job progress."""
        updates = {
            "status": status,
            "progress_percent": progress_percent,
        }

        if message:
            updates["progress_message"] = message

        if status == "started" and not updates.get("started_at"):
            updates["started_at"] = datetime.utcnow()
        elif status in ["completed", "failed"]:
            updates["completed_at"] = datetime.utcnow()

        stmt = (
            update(ProcessingJob)
            .where(ProcessingJob.job_id == job_id)
            .values(**updates)
            .returning(ProcessingJob)
        )

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()
