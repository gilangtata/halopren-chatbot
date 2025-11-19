"""
Celery Application Configuration for RAG Factory Template

Configures Celery to use Database as message broker and result backend.
No Redis dependency for async processing.
"""

import os
import logging
from celery import Celery
from celery.signals import task_prerun, task_postrun, task_failure

logger = logging.getLogger(__name__)

# Create Celery app
app = Celery("rag_factory")

# Import task modules explicitly to ensure they're registered
# This is more reliable than autodiscover_tasks for our structure
from app.workers import document_pipeline  # noqa: E402

# Import settings for configuration
from app.core.config import settings

# Load configuration from settings
app.conf.update(
    # Broker configuration (message queue) - Using Database
    broker_url=settings.celery_broker,
    broker_connection_retry=True,
    broker_connection_retry_on_startup=True,
    broker_connection_max_retries=10,

    # Result backend configuration (store task results) - Using Database
    result_backend=settings.celery_backend,
    result_expires=3600,  # Results expire after 1 hour

    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Timezone
    timezone="UTC",
    enable_utc=True,

    # Worker configuration
    worker_max_tasks_per_child=1000,
    worker_prefetch_multiplier=1,  # Reduced for database broker
    task_acks_late=True,
    task_reject_on_worker_lost=True,

    # Task routing and configuration
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minute hard limit
    task_soft_time_limit=25 * 60,  # 25 minute soft limit

    # Worker pool - Use threads for database broker to avoid connection issues
    worker_pool="threads",
    worker_concurrency=2,  # Reduced for database broker

    # Database broker options - removed for SQLA broker compatibility

    # Result backend options for database
    result_backend_transport_options={
        "retry_on_timeout": True,
    },
)

# Application instance to use
if __name__ == "__main__":
    app.start()


# ============================================================================
# Signals and Monitoring
# ============================================================================

@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, **kw):
    """Handler called before task execution"""
    logger.info(f"Task started: {task.name} [{task_id}]")


@task_postrun.connect
def task_postrun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, retval=None, state=None, **kw):
    """Handler called after successful task execution"""
    logger.info(f"Task completed: {task.name} [{task_id}] = {retval}")


@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, args=None, kwargs=None, traceback=None, **kw):
    """Handler called when task fails"""
    logger.error(f"Task failed: {task_id} with exception: {exception}\nTraceback: {traceback}")


# ============================================================================
# Example Tasks
# ============================================================================

@app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_document_task(self, document_id: int, chunk_size: int = 800):
    """
    Async task to process document and generate embeddings

    Args:
        document_id: ID of document to process
        chunk_size: Size of chunks for processing

    Returns:
        Dict with processing results
    """
    try:
        logger.info(f"Processing document {document_id}")

        # Your document processing logic here
        # result = process_document(document_id, chunk_size)

        return {
            "status": "success",
            "document_id": document_id,
            "chunks_processed": 0,  # Update with actual count
            "embeddings_generated": 0,  # Update with actual count
        }

    except Exception as exc:
        logger.error(f"Task failed: {exc}")
        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@app.task(bind=True, max_retries=3, default_retry_delay=60)
def generate_embeddings_task(self, document_chunk_id: int, embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"):
    """
    Async task to generate embeddings for document chunk

    Args:
        document_chunk_id: ID of document chunk
        embedding_model: Model to use for embeddings

    Returns:
        Dict with embedding results
    """
    try:
        logger.info(f"Generating embeddings for chunk {document_chunk_id}")

        # Your embedding generation logic here
        # embedding = generate_embedding(document_chunk_id, embedding_model)

        return {
            "status": "success",
            "chunk_id": document_chunk_id,
            "model": embedding_model,
            "dimensions": 384,  # Update with actual dimensions
        }

    except Exception as exc:
        logger.error(f"Task failed: {exc}")
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@app.task
def index_embeddings_task(document_id: int, chunks_count: int):
    """
    Async task to index embeddings in vector database

    Args:
        document_id: Document ID
        chunks_count: Number of chunks indexed

    Returns:
        Dict with indexing results
    """
    logger.info(f"Indexing embeddings for document {document_id} ({chunks_count} chunks)")

    # Your indexing logic here
    # index_document(document_id, chunks_count)

    return {
        "status": "success",
        "document_id": document_id,
        "chunks_indexed": chunks_count,
    }


# ============================================================================
# No more scheduled tasks (Celery Beat removed)
# ============================================================================
# All periodic tasks have been removed as per user request
# Async processing will continue with Celery workers only


# ============================================================================
# Celery CLI Commands
# ============================================================================

if __name__ == "__main__":
    """
    Usage:

    # Start Celery worker
    celery -A app.celery_app worker --loglevel=info --concurrency=4

    # Celery Beat has been removed - no more scheduled tasks
    # celery -A app.celery_app beat --loglevel=info  # REMOVED

    # Start Celery Flower (monitoring UI)
    celery -A app.celery_app flower --port=5555

    # Monitor tasks in real-time
    celery -A app.celery_app events

    # Inspect active tasks
    celery -A app.celery_app inspect active

    # Get statistics
    celery -A app.celery_app inspect stats

    # Purge all tasks
    celery -A app.celery_app purge
    """
    pass
