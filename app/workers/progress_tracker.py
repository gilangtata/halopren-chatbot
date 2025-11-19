"""
Progress Tracker Utility for Celery Tasks

Helper function to update ProcessingJob records from background Celery tasks.
"""

import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


def update_job_progress(
    job_id: str,
    status: str,
    progress_percent: int,
    progress_message: Optional[str] = None,
    error_message: Optional[str] = None,
    document_id: Optional[int] = None
) -> None:
    """
    Update ProcessingJob progress from Celery tasks.

    Args:
        job_id: Celery task ID
        status: Job status (pending, started, completed, failed)
        progress_percent: Progress 0-100 (integer)
        progress_message: Optional progress message
        error_message: Optional error message
        document_id: Optional document ID to find job by document if job_id not found
    """
    from sqlalchemy.orm import Session
    from app.core.database import SyncSessionLocal
    from app.models.document import ProcessingJob

    db: Session = SyncSessionLocal()
    try:
        # First try to find by job_id
        job = db.query(ProcessingJob).filter(
            ProcessingJob.job_id == job_id
        ).first()

        # If not found and document_id provided, find by document_id
        if not job and document_id:
            job = db.query(ProcessingJob).filter(
                ProcessingJob.document_id == document_id,
                ProcessingJob.status.in_(['pending', 'started'])
            ).order_by(ProcessingJob.created_at.desc()).first()

            if job:
                logger.info(f"Found job by document_id {document_id}: job_id={job.job_id}, using task_id={job_id}")

        if job:
            job.status = status
            job.progress_percent = progress_percent

            if progress_message:
                job.progress_message = progress_message

            if error_message:
                job.error_message = error_message

            if status == "started" and not job.started_at:
                job.started_at = datetime.utcnow()

            if status in ["completed", "failed"]:
                job.completed_at = datetime.utcnow()

            db.commit()
            logger.info(f"Updated job {job.job_id}: {status} ({progress_percent}%) - {progress_message or ''}")
        else:
            logger.warning(f"ProcessingJob not found for job_id: {job_id}, document_id: {document_id}")

    except Exception as e:
        logger.error(f"Error updating job progress: {e}")
        db.rollback()
    finally:
        db.close()
