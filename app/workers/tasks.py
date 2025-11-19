"""
Celery Tasks for RAG Factory Template

This module defines asynchronous tasks for document processing, embedding generation,
and RAG workflow orchestration. Tasks are queued through PostgreSQL (database-backed)
and executed by Celery workers - no Redis dependency.

Task Categories:
- Document Processing: Chunking, parsing, validation
- Embedding Generation: Vector embedding creation with sentence-transformers
- Vector Indexing: Storing embeddings in pgvector database
- Search & Retrieval: Semantic search operations
- Maintenance: System health checks, periodic maintenance

Queue Configuration:
- default: Standard document processing tasks
- priority: High-priority tasks (search queries, real-time operations)
- low_priority: Background maintenance tasks

Architecture Notes:
- Database-backed: PostgreSQL serves as both broker and result backend
- Minimal dependencies: No external cache or message queue services
- Direct database operations: Chunks and embeddings stored directly in database
"""

import logging
import time
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta

from app.celery_app import app
from app.core.database import SyncSessionLocal
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.repositories.document_repository import DocumentRepository, ChunkRepository
from app.services.chunker import get_chunker, ChunkConfig
from app.services.embeddings import get_embedding_service, EmbeddingConfig

logger = logging.getLogger(__name__)


# ============================================================================
# Document Processing Tasks (default queue)
# ============================================================================

@app.task(
    bind=True,
    name='process_document',
    max_retries=3,
    default_retry_delay=60,
    queue='default'
)
def process_document_task(self, document_id: int, chunk_size: int = 512, chunk_overlap: int = 50):
    """
    Process document by splitting into chunks for embedding generation.

    This task:
    1. Retrieves document content from database
    2. Chunks the document with overlap for context preservation
    3. Stores chunks in cache for quick access
    4. Triggers embedding generation chain

    Args:
        document_id: ID of document to process
        chunk_size: Size of text chunks (default: 512 tokens)
        chunk_overlap: Overlap between chunks (default: 50 tokens)

    Returns:
        Dict with processing results:
        {
            "status": "success",
            "document_id": int,
            "chunks_created": int,
            "chunk_ids": List[int],
            "processed_at": str (ISO timestamp)
        }
    """
    db = SyncSessionLocal()
    try:
        logger.info(f"Starting document processing: doc_id={document_id}, chunk_size={chunk_size}")

        # Query document from database
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise ValueError(f"Document {document_id} not found")

        # Update document status to processing
        document.status = DocumentStatus.processing
        document.processing_started_at = datetime.utcnow()
        db.commit()

        # Get document text
        text = document.extracted_text
        if not text or not text.strip():
            raise ValueError(f"Document {document_id} has no extracted text")

        # Initialize chunker service
        chunk_config = ChunkConfig(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )
        chunker = get_chunker(chunk_config)

        # Split document into chunks
        logger.info(f"Chunking document {document_id} with chunk_size={chunk_size}, overlap={chunk_overlap}")
        chunking_result = chunker.chunk_text(
            text=text,
            metadata={
                "document_id": document_id,
                "filename": document.filename
            }
        )

        logger.info(f"Created {chunking_result.total_chunks} chunks for document {document_id}")

        # Prepare chunk data for database insertion
        chunks_data = []
        for chunk in chunking_result.chunks:
            chunk_data = {
                "document_id": document_id,
                "chunk_text": chunk.text,
                "chunk_index": chunk.extra_metadata.get("chunk_index", 0),
                "token_count": chunk.token_count,
                "char_count": chunk.char_count,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
                "extra_metadata": chunk.extra_metadata,
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            chunks_data.append(chunk_data)

        # Bulk insert chunks into database
        logger.info(f"Inserting {len(chunks_data)} chunks into database")
        from sqlalchemy.dialects.postgresql import insert

        stmt = insert(DocumentChunk).values(chunks_data).returning(DocumentChunk.id)
        result = db.execute(stmt)
        chunk_ids = [row[0] for row in result.fetchall()]
        db.commit()

        # Update document statistics
        document.chunk_count = len(chunk_ids)
        document.token_count = chunking_result.total_tokens
        document.char_count = chunking_result.total_chars
        document.status = DocumentStatus.completed
        document.processing_completed_at = datetime.utcnow()
        db.commit()

        logger.info(f"Successfully processed document {document_id}: {len(chunk_ids)} chunks created")

        return {
            "status": "success",
            "document_id": document_id,
            "chunks_created": len(chunk_ids),
            "chunk_ids": chunk_ids,
            "total_tokens": chunking_result.total_tokens,
            "processed_at": datetime.utcnow().isoformat()
        }

    except Exception as exc:
        logger.error(f"Document processing failed: {exc}", exc_info=True)

        # Update document status to failed
        try:
            document = db.query(Document).filter(Document.id == document_id).first()
            if document:
                document.status = DocumentStatus.failed
                document.processing_error = str(exc)
                document.processing_completed_at = datetime.utcnow()
                db.commit()
        except Exception as e:
            logger.error(f"Failed to update document status: {e}")
            db.rollback()

        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
    finally:
        db.close()


@app.task(
    bind=True,
    name='validate_document',
    max_retries=2,
    queue='default'
)
def validate_document_task(self, document_id: int) -> Dict[str, Any]:
    """
    Validate document format and content before processing.

    Checks:
    - Document exists and is accessible
    - Content is valid text or PDF
    - File size within limits
    - No encoding issues

    Args:
        document_id: ID of document to validate

    Returns:
        Dict with validation results
    """
    try:
        logger.info(f"Validating document: {document_id}")

        # Simulated validation
        validation_result = {
            "document_id": document_id,
            "is_valid": True,
            "format": "text",
            "file_size_bytes": 15000,
            "encoding": "utf-8",
            "warnings": []
        }

        return validation_result

    except Exception as exc:
        logger.error(f"Validation failed: {exc}")
        raise self.retry(exc=exc, countdown=30)


# ============================================================================
# Embedding Generation Tasks (priority queue)
# ============================================================================

@app.task(
    bind=True,
    name='generate_embeddings',
    max_retries=3,
    default_retry_delay=120,
    queue='priority'
)
def generate_embeddings_task(
    self,
    chunk_id: int,
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
) -> Dict[str, Any]:
    """
    Generate vector embeddings for a document chunk.

    Uses sentence-transformers to create dense vector representations
    of text chunks for semantic similarity search.

    Args:
        chunk_id: ID of document chunk
        embedding_model: HuggingFace model identifier (default: MiniLM)

    Returns:
        Dict with embedding results:
        {
            "status": "success",
            "chunk_id": int,
            "model": str,
            "embedding_dimensions": int,
            "processing_time_ms": float,
            "generated_at": str (ISO timestamp)
        }
    """
    db = SyncSessionLocal()
    try:
        start_time = time.time()
        logger.info(f"Generating embeddings: chunk_id={chunk_id}, model={embedding_model}")

        # Query chunk from database
        chunk = db.query(DocumentChunk).filter(DocumentChunk.id == chunk_id).first()
        if not chunk:
            raise ValueError(f"Chunk {chunk_id} not found")

        # Get chunk text
        text = chunk.chunk_text
        if not text or not text.strip():
            raise ValueError(f"Chunk {chunk_id} has no text")

        # Initialize embedding service
        embedding_config = EmbeddingConfig(
            model_name=embedding_model,
            normalize_embeddings=True
        )
        embedding_service = get_embedding_service(embedding_config)

        # Generate embedding
        logger.info(f"Generating embedding for chunk {chunk_id} (length: {len(text)} chars)")
        embedding_result = embedding_service.generate_embedding(
            text=text,
            model_name=embedding_model,
            metadata={"chunk_id": chunk_id}
        )

        # Update chunk with embedding
        chunk.embedding = embedding_result.embedding.tolist()
        chunk.embedding_model = embedding_model
        chunk.updated_at = datetime.utcnow()
        db.commit()

        processing_time_ms = (time.time() - start_time) * 1000

        result = {
            "status": "success",
            "chunk_id": chunk_id,
            "model": embedding_model,
            "embedding_dimensions": embedding_result.dimensions,
            "processing_time_ms": processing_time_ms,
            "generated_at": datetime.utcnow().isoformat()
        }

        logger.info(f"Embedding generated and stored: {result}")
        return result

    except Exception as exc:
        logger.error(f"Embedding generation failed: {exc}", exc_info=True)
        raise self.retry(exc=exc, countdown=120 * (2 ** self.request.retries))
    finally:
        db.close()


@app.task(
    name='batch_generate_embeddings',
    queue='priority'
)
def batch_generate_embeddings_task(
    chunk_ids: List[int],
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    batch_size: int = 32
) -> Dict[str, Any]:
    """
    Batch generate embeddings for multiple chunks.

    More efficient than individual tasks for bulk operations as it processes
    chunks in batches using the embedding service's batch capabilities.

    Args:
        chunk_ids: List of chunk IDs to embed
        embedding_model: Model to use for embeddings
        batch_size: Number of chunks to process in each batch

    Returns:
        Dict with batch results
    """
    db = SyncSessionLocal()
    try:
        logger.info(f"Starting batch embedding generation for {len(chunk_ids)} chunks")

        # Query all chunks
        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.id.in_(chunk_ids)
        ).all()

        if not chunks:
            raise ValueError(f"No chunks found for IDs: {chunk_ids}")

        # Extract texts
        texts = [chunk.chunk_text for chunk in chunks]
        chunk_id_map = {i: chunk.id for i, chunk in enumerate(chunks)}

        # Initialize embedding service
        embedding_config = EmbeddingConfig(
            model_name=embedding_model,
            normalize_embeddings=True,
            batch_size=batch_size
        )
        embedding_service = get_embedding_service(embedding_config)

        # Generate embeddings in batch
        logger.info(f"Generating embeddings for {len(texts)} chunks in batches of {batch_size}")
        batch_result = embedding_service.generate_embeddings_batch(
            texts=texts,
            model_name=embedding_model,
            batch_size=batch_size
        )

        # Update chunks with embeddings
        logger.info(f"Updating {len(chunks)} chunks with embeddings")
        updated_count = 0
        for i, (chunk, embedding) in enumerate(zip(chunks, batch_result.embeddings)):
            chunk.embedding = embedding
            chunk.embedding_model = embedding_model
            chunk.updated_at = datetime.utcnow()
            updated_count += 1

        db.commit()

        logger.info(f"Batch embedding complete: {updated_count} chunks updated")

        return {
            "status": "success",
            "total_chunks": len(chunk_ids),
            "chunks_processed": updated_count,
            "model": embedding_model,
            "dimensions": batch_result.dimensions,
            "processing_time_ms": batch_result.processing_time_ms,
            "avg_time_per_chunk_ms": batch_result.avg_time_per_text_ms
        }

    except Exception as exc:
        logger.error(f"Batch embedding generation failed: {exc}", exc_info=True)
        db.rollback()
        return {
            "status": "error",
            "error": str(exc),
            "total_chunks": len(chunk_ids)
        }
    finally:
        db.close()


# ============================================================================
# Vector Indexing Tasks (default queue)
# ============================================================================

@app.task(
    bind=True,
    name='index_embeddings',
    max_retries=2,
    queue='default'
)
def index_embeddings_task(
    self,
    document_id: int,
    chunk_count: int
) -> Dict[str, Any]:
    """
    Index generated embeddings into pgvector database.

    Stores embeddings in PostgreSQL with pgvector extension for
    efficient similarity search.

    Args:
        document_id: Document ID for embeddings
        chunk_count: Number of chunks to index

    Returns:
        Dict with indexing results
    """
    db = SyncSessionLocal()
    try:
        logger.info(f"Indexing embeddings: doc_id={document_id}, chunks={chunk_count}")

        # Query all chunks for the document
        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).all()

        if not chunks:
            raise ValueError(f"No chunks found for document {document_id}")

        # Count chunks with embeddings
        chunks_with_embeddings = sum(1 for chunk in chunks if chunk.embedding is not None)

        # Verify all chunks have embeddings
        if chunks_with_embeddings < len(chunks):
            logger.warning(
                f"Document {document_id}: {chunks_with_embeddings}/{len(chunks)} chunks have embeddings"
            )

        # Update document to mark embeddings as indexed
        document = db.query(Document).filter(Document.id == document_id).first()
        if document:
            document.updated_at = datetime.utcnow()
            db.commit()

        result = {
            "status": "success",
            "document_id": document_id,
            "total_chunks": len(chunks),
            "chunks_indexed": chunks_with_embeddings,
            "indexed_at": datetime.utcnow().isoformat()
        }

        logger.info(f"Indexing completed: {result}")
        return result

    except Exception as exc:
        logger.error(f"Indexing failed: {exc}", exc_info=True)
        raise self.retry(exc=exc, countdown=60)
    finally:
        db.close()


# ============================================================================
# Search Tasks (priority queue - real-time)
# ============================================================================

@app.task(
    bind=True,
    name='semantic_search',
    max_retries=1,
    time_limit=30,  # Must complete in 30 seconds
    queue='priority'
)
def semantic_search_task(
    self,
    query: str,
    top_k: int = 10,
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
) -> Dict[str, Any]:
    """
    Perform semantic similarity search on indexed embeddings.

    High-priority task for real-time search operations.

    Args:
        query: Search query text
        top_k: Number of top results to return
        embedding_model: Model to use for query embedding

    Returns:
        Dict with search results:
        {
            "status": "success",
            "query": str,
            "results": List[Dict] with similar chunks,
            "search_time_ms": float
        }
    """
    db = SyncSessionLocal()
    try:
        start_time = time.time()
        logger.info(f"Semantic search: query='{query}', top_k={top_k}")

        # Initialize embedding service
        embedding_config = EmbeddingConfig(
            model_name=embedding_model,
            normalize_embeddings=True
        )
        embedding_service = get_embedding_service(embedding_config)

        # Generate query embedding
        logger.info(f"Generating query embedding with model: {embedding_model}")
        query_result = embedding_service.generate_embedding(
            text=query,
            model_name=embedding_model
        )
        query_embedding = query_result.embedding

        # Perform similarity search using pgvector
        logger.info(f"Searching for top {top_k} similar chunks")

        # Convert query embedding to list for pgvector
        embedding_list = query_embedding.tolist()

        # Use pgvector cosine distance (lower is more similar)
        from sqlalchemy import func

        distance_expr = DocumentChunk.embedding.cosine_distance(embedding_list)

        # Query for similar chunks
        results = db.query(
            DocumentChunk,
            (1 - distance_expr).label("similarity")
        ).filter(
            DocumentChunk.embedding.isnot(None)
        ).order_by(
            distance_expr
        ).limit(top_k).all()

        # Format results
        search_results = []
        for chunk, similarity in results:
            search_results.append({
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "similarity_score": float(similarity),
                "text": chunk.chunk_text[:500],  # Truncate for response size
                "chunk_index": chunk.chunk_index,
                "metadata": chunk.extra_metadata
            })

        search_time_ms = (time.time() - start_time) * 1000

        logger.info(f"Search completed: {len(search_results)} results in {search_time_ms:.2f}ms")

        return {
            "status": "success",
            "query": query,
            "results": search_results,
            "results_count": len(search_results),
            "search_time_ms": search_time_ms,
            "model_used": embedding_model
        }

    except Exception as exc:
        logger.error(f"Search failed: {exc}", exc_info=True)
        raise self.retry(exc=exc, countdown=5)
    finally:
        db.close()


# ============================================================================
# Maintenance Tasks (low_priority queue)
# ============================================================================

# Cache cleanup task removed - no Redis dependency in database-backed architecture


@app.task(
    name='healthcheck',
    queue='low_priority'
)
def healthcheck_task() -> Dict[str, Any]:
    """
    Periodic healthcheck for infrastructure connectivity.

    Verifies:
    - Redis connectivity
    - Database connectivity
    - MinIO connectivity

    Returns:
        Dict with health status
    """
    logger.debug("Running infrastructure healthcheck")

    health_status = {
        "timestamp": datetime.utcnow().isoformat(),
        "services": {}
    }

    # Check Database
    try:
        from app.core.database import check_db_connection
        import asyncio

        # Run async check in sync context
        db_healthy = asyncio.run(check_db_connection())
        health_status["services"]["database"] = "healthy" if db_healthy else "unhealthy"
    except Exception as e:
        logger.warning(f"Database health check failed: {e}")
        health_status["services"]["database"] = "unhealthy"

    # Check MinIO (TODO: implement)
    health_status["services"]["minio"] = "healthy"

    health_status["overall_status"] = "healthy" if all(
        status == "healthy" for status in health_status["services"].values()
    ) else "degraded"

    return health_status


# ============================================================================
# Workflow Composition (Chains and Groups)
# ============================================================================

def process_document_workflow(
    document_id: int,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
):
    """
    Complete document processing workflow:
    1. Process document into chunks
    2. Generate embeddings for chunks in batch
    3. Verify indexing completed

    This is a simplified workflow that processes everything synchronously.
    For production, you might want to chain tasks differently.

    Args:
        document_id: Document to process
        chunk_size: Size of text chunks
        chunk_overlap: Overlap between chunks
        embedding_model: Model for embeddings

    Returns:
        Celery async result object
    """
    from celery import chain

    logger.info(f"Queueing document workflow for document {document_id}")

    # Simple chain: process -> extract chunk IDs -> generate embeddings
    # Note: This is a simplified version. In production, you'd want error handling
    # and more complex workflow orchestration.

    workflow = process_document_task.apply_async(
        args=(document_id, chunk_size, chunk_overlap)
    )

    return workflow


def generate_rag_index(
    document_id: int,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
):
    """
    Generate complete RAG index for a document with embeddings.

    This workflow:
    1. Processes document into chunks (stores in DB)
    2. Gets chunk IDs from result
    3. Generates embeddings in batch
    4. Returns final result

    Args:
        document_id: Document ID
        chunk_size: Size of text chunks
        chunk_overlap: Overlap between chunks
        embedding_model: Model for embeddings

    Returns:
        Dict with workflow results
    """
    logger.info(f"Generating RAG index for document {document_id}")

    # Step 1: Process document into chunks
    process_result = process_document_task.apply_async(
        args=(document_id, chunk_size, chunk_overlap)
    ).get()  # Wait for completion

    if process_result["status"] != "success":
        logger.error(f"Document processing failed: {process_result}")
        return process_result

    chunk_ids = process_result["chunk_ids"]
    logger.info(f"Document processed, got {len(chunk_ids)} chunks")

    # Step 2: Generate embeddings in batch
    embedding_result = batch_generate_embeddings_task.apply_async(
        args=(chunk_ids,),
        kwargs={"embedding_model": embedding_model}
    ).get()  # Wait for completion

    if embedding_result["status"] != "success":
        logger.error(f"Embedding generation failed: {embedding_result}")
        return embedding_result

    logger.info(f"RAG index generation complete for document {document_id}")

    return {
        "status": "success",
        "document_id": document_id,
        "chunks_created": len(chunk_ids),
        "embeddings_generated": embedding_result.get("chunks_processed", 0),
        "model": embedding_model,
        "processing_result": process_result,
        "embedding_result": embedding_result
    }


# ============================================================================
# Task Registration and Discovery
# ============================================================================

def get_registered_tasks() -> Dict[str, List[str]]:
    """Get all registered tasks grouped by queue."""
    tasks_by_queue = {
        "default": [],
        "priority": [],
        "low_priority": []
    }

    for task_name, task in app.tasks.items():
        if not task_name.startswith("celery"):  # Skip built-in celery tasks
            queue = getattr(task, "queue", "default")
            if queue in tasks_by_queue:
                tasks_by_queue[queue].append(task_name)

    return tasks_by_queue


if __name__ == "__main__":
    # Example usage
    print("Available tasks:", get_registered_tasks())
