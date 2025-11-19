"""
Task registration module to avoid circular imports.
This module imports and registers all Celery tasks.
"""

from app.celery_app import app

# Import all task modules to register their tasks
from app.workers import document_pipeline

# Explicitly register the document pipeline tasks
__all__ = ['app']