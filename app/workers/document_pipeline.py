"""
Document Processing Pipeline Celery Tasks

Implements complete document processing workflow:
1. PDF text extraction
2. Semantic chunking
3. Embedding generation
4. Vector database indexing
"""

import logging
import time
import gc
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path

from celery import chain, group, chord
from sqlalchemy.orm import Session

from app.celery_app import app
from app.core.database import SyncSessionLocal
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.services.pdf_extractor import get_pdf_extractor
from app.services.chunker import get_chunker, ChunkConfig, ChunkingStrategy
from app.services.embeddings import get_embedding_service, EmbeddingConfig
from app.workers.progress_tracker import update_job_progress

logger = logging.getLogger(__name__)


# ============================================================================
# Document Processing Pipeline Tasks
# ============================================================================

@app.task(
    bind=True,
    name='extract_pdf_text',
    max_retries=3,
    default_retry_delay=60,
    queue='default'
)
def extract_pdf_text_task(self, document_id: int) -> Dict[str, Any]:
    """
    Extract text from PDF document.

    Args:
        document_id: Document ID to process

    Returns:
        Dict with extraction results
    """
    try:
        start_time = time.time()
        logger.info(f"Starting PDF extraction for document {document_id}")

        # Get database session
        db: Session = SyncSessionLocal()

        try:
            # Get document
            document = db.query(Document).filter(Document.id == document_id).first()
            if not document:
                raise ValueError(f"Document {document_id} not found")

            # Update status
            document.status = DocumentStatus.processing
            document.processing_started_at = datetime.utcnow()
            db.commit()

            # Update progress: Starting extraction
            update_job_progress(
                job_id=self.request.id,
                status="started",
                progress_percent=0,
                progress_message="Starting PDF text extraction",
                document_id=document_id
            )

            # Extract PDF
            pdf_extractor = get_pdf_extractor()
            extraction_result = pdf_extractor.extract_from_file(document.file_path)

            # Force garbage collection after PDF extraction to free memory
            gc.collect()

            # Update document with extracted text and metadata
            document.extracted_text = extraction_result.text
            document.page_count = extraction_result.metadata.page_count
            document.char_count = extraction_result.total_chars
            document.title = extraction_result.metadata.title or document.title
            document.author = extraction_result.metadata.author

            # Store metadata (ensure it's a dict)
            existing_metadata = document.extra_metadata if isinstance(document.extra_metadata, dict) else {}
            document.extra_metadata = {
                **existing_metadata,
                "extraction_method": extraction_result.extraction_method,
                "extraction_errors": extraction_result.errors,
                "pdf_metadata": {
                    "creator": extraction_result.metadata.creator,
                    "producer": extraction_result.metadata.producer,
                    "creation_date": extraction_result.metadata.creation_date,
                }
            }

            db.commit()

            # Update progress: Extraction complete
            update_job_progress(
                job_id=self.request.id,
                status="started",
                progress_percent=25,
                progress_message=f"Text extraction completed: {len(extraction_result.text)} characters",
                document_id=document_id
            )

            processing_time = (time.time() - start_time) * 1000

            result = {
                "status": "success",
                "document_id": document_id,
                "text_length": len(extraction_result.text),
                "page_count": extraction_result.total_pages,
                "char_count": extraction_result.total_chars,
                "processing_time_ms": processing_time
            }

            logger.info(f"PDF extraction completed: {result}")

            # Clean up extraction_result from memory
            del extraction_result
            gc.collect()

            return result

        finally:
            db.close()

    except Exception as exc:
        logger.error(f"PDF extraction failed for document {document_id}: {exc}", exc_info=True)

        # Update progress: Failed
        update_job_progress(
            job_id=self.request.id,
            status="failed",
            progress_percent=0,
            error_message=str(exc),
            document_id=document_id
        )

        # Update document status
        db = SyncSessionLocal()
        try:
            document = db.query(Document).filter(Document.id == document_id).first()
            if document:
                document.status = DocumentStatus.failed
                document.processing_error = str(exc)
                db.commit()
        finally:
            db.close()

        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@app.task(
    bind=True,
    name='chunk_document',
    max_retries=3,
    default_retry_delay=60,
    queue='default'
)
def chunk_document_task(
    self,
    document_id: int,
    chunk_size: int = 750,
    chunk_overlap: int = 75,
    strategy: str = "semantic"
) -> Dict[str, Any]:
    """
    Chunk document text into semantic chunks.

    Args:
        document_id: Document ID
        chunk_size: Target token size per chunk
        chunk_overlap: Overlap tokens between chunks
        strategy: Chunking strategy

    Returns:
        Dict with chunking results
    """
    try:
        start_time = time.time()
        logger.info(f"Starting document chunking for document {document_id}")

        db: Session = SyncSessionLocal()

        try:
            # Get document
            document = db.query(Document).filter(Document.id == document_id).first()
            if not document:
                raise ValueError(f"Document {document_id} not found")

            if not document.extracted_text:
                raise ValueError(f"Document {document_id} has no extracted text")

            # Update progress: Starting chunking
            update_job_progress(
                job_id=self.request.id,
                status="started",
                progress_percent=25,
                progress_message="Starting document chunking",
                document_id=document_id
            )

            # Configure chunker
            chunk_config = ChunkConfig(
                strategy=ChunkingStrategy(strategy),
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap
            )

            chunker = get_chunker(chunk_config)

            # Chunk the document
            chunking_result = chunker.chunk_text(
                document.extracted_text,
                metadata={
                    "document_id": document_id,
                    "filename": document.filename,
                    "title": document.title
                }
            )

            # Prepare chunk data for bulk insert
            chunks_data = []
            for chunk in chunking_result.chunks:
                chunks_data.append({
                    "document_id": document_id,
                    "chunk_text": chunk.text,
                    "chunk_index": chunk.extra_metadata["chunk_index"],
                    "token_count": chunk.token_count,
                    "char_count": chunk.char_count,
                    "start_char": chunk.start_char,
                    "end_char": chunk.end_char,
                    "extra_metadata": chunk.extra_metadata
                })

            # Bulk insert chunks
            db.bulk_insert_mappings(DocumentChunk, chunks_data)

            # Update document statistics
            document.chunk_count = len(chunks_data)
            document.token_count = chunking_result.total_tokens

            db.commit()

            # Update progress: Chunking complete
            update_job_progress(
                job_id=self.request.id,
                status="started",
                progress_percent=50,
                progress_message=f"Chunking completed: {len(chunks_data)} chunks created",
                document_id=document_id
            )

            processing_time = (time.time() - start_time) * 1000

            result = {
                "status": "success",
                "document_id": document_id,
                "chunks_created": len(chunks_data),
                "total_tokens": chunking_result.total_tokens,
                "strategy": strategy,
                "processing_time_ms": processing_time
            }

            logger.info(f"Document chunking completed: {result}")
            return result

        finally:
            db.close()

    except Exception as exc:
        logger.error(f"Document chunking failed for document {document_id}: {exc}", exc_info=True)

        # Update progress: Failed
        update_job_progress(
            job_id=self.request.id,
            status="failed",
            progress_percent=25,
            error_message=str(exc),
            document_id=document_id
        )

        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@app.task(
    bind=True,
    name='generate_chunk_embeddings',
    max_retries=3,
    default_retry_delay=120,
    queue='priority'
)
def generate_chunk_embeddings_task(
    self,
    document_id: int,
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
    batch_size: int = 32
) -> Dict[str, Any]:
    """
    Generate embeddings for all chunks of a document.

    Args:
        document_id: Document ID
        model_name: Embedding model name
        batch_size: Batch size for embedding generation

    Returns:
        Dict with embedding generation results
    """
    try:
        start_time = time.time()
        logger.info(f"Starting embedding generation for document {document_id}")

        db: Session = SyncSessionLocal()

        try:
            # Get all chunks for document
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == document_id)
                .order_by(DocumentChunk.chunk_index)
                .all()
            )

            if not chunks:
                raise ValueError(f"No chunks found for document {document_id}")

            logger.info(f"Generating embeddings for {len(chunks)} chunks")

            # Update progress: Starting embedding generation
            update_job_progress(
                job_id=self.request.id,
                status="started",
                progress_percent=50,
                progress_message="Starting embedding generation",
                document_id=document_id
            )

            # Configure embedding service
            embedding_config = EmbeddingConfig(
                model_name=model_name,
                batch_size=batch_size,
                show_progress_bar=False
            )

            embedding_service = get_embedding_service(embedding_config)

            # Extract texts
            chunk_texts = [chunk.chunk_text for chunk in chunks]

            # Generate embeddings in smaller batches to reduce memory usage
            # Use batch_size of 16 instead of 32 for memory efficiency
            effective_batch_size = min(batch_size, 16)

            batch_result = embedding_service.generate_embeddings_batch(
                texts=chunk_texts,
                model_name=model_name,
                batch_size=effective_batch_size
            )

            # Update chunks with embeddings
            for chunk, embedding in zip(chunks, batch_result.embeddings):
                chunk.embedding = embedding
                chunk.embedding_model = model_name

            db.commit()

            # Clear temporary variables to free memory
            del chunk_texts
            del batch_result
            gc.collect()

            # Update progress: Embeddings complete
            update_job_progress(
                job_id=self.request.id,
                status="started",
                progress_percent=75,
                progress_message=f"Embedding generation completed: {len(chunks)} chunks processed",
                document_id=document_id
            )

            processing_time = (time.time() - start_time) * 1000

            result = {
                "status": "success",
                "document_id": document_id,
                "chunks_embedded": len(chunks),
                "model": model_name,
                "dimensions": batch_result.dimensions,
                "processing_time_ms": processing_time,
                "avg_time_per_chunk_ms": batch_result.avg_time_per_text_ms
            }

            logger.info(f"Embedding generation completed: {result}")
            return result

        finally:
            db.close()

    except Exception as exc:
        logger.error(f"Embedding generation failed for document {document_id}: {exc}", exc_info=True)

        # Update progress: Failed
        update_job_progress(
            job_id=self.request.id,
            status="failed",
            progress_percent=50,
            error_message=str(exc),
            document_id=document_id
        )

        raise self.retry(exc=exc, countdown=120 * (2 ** self.request.retries))


@app.task(
    bind=True,
    name='finalize_document_processing',
    max_retries=2,
    queue='default'
)
def finalize_document_processing_task(self, document_id: int) -> Dict[str, Any]:
    """
    Finalize document processing and update status.

    Args:
        document_id: Document ID

    Returns:
        Dict with finalization results
    """
    try:
        logger.info(f"Finalizing document processing for document {document_id}")

        db: Session = SyncSessionLocal()

        try:
            document = db.query(Document).filter(Document.id == document_id).first()
            if not document:
                raise ValueError(f"Document {document_id} not found")

            # Update status
            document.status = DocumentStatus.completed
            document.processing_completed_at = datetime.utcnow()

            db.commit()

            # Update progress: Processing complete
            update_job_progress(
                job_id=self.request.id,
                status="completed",
                progress_percent=100,
                progress_message="Document processing completed successfully",
                document_id=document_id
            )

            result = {
                "status": "success",
                "document_id": document_id,
                "page_count": document.page_count,
                "chunk_count": document.chunk_count,
                "completed_at": document.processing_completed_at.isoformat()
            }

            logger.info(f"Document processing finalized: {result}")
            return result

        finally:
            db.close()

    except Exception as exc:
        logger.error(f"Document finalization failed: {exc}", exc_info=True)

        # Update progress: Failed
        update_job_progress(
            job_id=self.request.id,
            status="failed",
            progress_percent=75,
            error_message=str(exc),
            document_id=document_id
        )

        raise self.retry(exc=exc, countdown=60)


# ============================================================================
# Workflow Composition
# ============================================================================

def process_document_complete_workflow(
    document_id: int,
    chunk_size: int = 750,
    chunk_overlap: int = 75,
    chunking_strategy: str = "semantic",
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    batch_size: int = 32
):
    """
    Complete document processing workflow.

    Chains together:
    1. PDF text extraction
    2. Document chunking
    3. Embedding generation
    4. Finalization

    Args:
        document_id: Document ID to process
        chunk_size: Chunk size in tokens
        chunk_overlap: Overlap between chunks
        chunking_strategy: Chunking strategy to use
        embedding_model: Model for embeddings
        batch_size: Batch size for embeddings

    Returns:
        Celery async result
    """
    logger.info(
        f"Starting complete workflow for document {document_id}: "
        f"chunk_size={chunk_size}, strategy={chunking_strategy}, "
        f"model={embedding_model}"
    )

    # Define the workflow chain
    workflow = chain(
        # Step 1: Extract PDF text
        extract_pdf_text_task.si(document_id),

        # Step 2: Chunk the document
        chunk_document_task.si(
            document_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            strategy=chunking_strategy
        ),

        # Step 3: Generate embeddings
        generate_chunk_embeddings_task.si(
            document_id,
            model_name=embedding_model,
            batch_size=batch_size
        ),

        # Step 4: Finalize
        finalize_document_processing_task.si(document_id)
    )

    return workflow.apply_async()


def process_multiple_documents_workflow(
    document_ids: List[int],
    **workflow_kwargs
):
    """
    Process multiple documents in parallel.

    Args:
        document_ids: List of document IDs
        **workflow_kwargs: Arguments for process_document_complete_workflow

    Returns:
        Celery group result
    """
    logger.info(f"Starting parallel workflow for {len(document_ids)} documents")

    # Create a group of workflows
    workflows = group([
        process_document_complete_workflow(doc_id, **workflow_kwargs)
        for doc_id in document_ids
    ])

    return workflows.apply_async()
