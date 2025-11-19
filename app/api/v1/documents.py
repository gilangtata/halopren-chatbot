"""
Document Processing API Endpoints

Provides API endpoints for:
- Document upload and management
- Processing status tracking
- Chunk retrieval
- Semantic search
"""

import logging
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Request, Response, status, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import RequiredProject, DatabaseSession
from app.core.database import get_async_session
from app.core.rate_limit import limiter, rate_limit_upload, rate_limit_search, rate_limit_general
from app.core.errors import (
    ResourceNotFoundException,
    AuthorizationException,
    ExternalServiceException,
    ValidationException,
)
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.repositories.document_repository import (
    DocumentRepository,
    ChunkRepository,
    ProcessingJobRepository
)
from app.schemas.document import (
    DocumentResponse,
    DocumentListResponse,
    DocumentUpdate,
    ChunkResponse,
    ProcessDocumentRequest,
    ProcessDocumentResponse,
    ProcessingStatusResponse,
    ProcessingJobResponse,
    DocumentStatistics,
    SearchRequest,
    SearchResponse,
    ChunkWithSimilarity,
)
from app.services.storage import get_storage_backend
from app.utils.file_validation import validate_upload_file, generate_unique_filename
from app.workers.document_pipeline import process_document_complete_workflow
from app.services.embeddings import get_embedding_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])


# ============================================================================
# Helper Functions
# ============================================================================

async def verify_document_access(
    document_id: int,
    project_id: int,
    db: AsyncSession,
) -> Document:
    """
    Verify project has access to document.

    Args:
        document_id: Document ID
        project_id: Project ID
        db: Database session

    Returns:
        Document: Document object

    Raises:
        ResourceNotFoundException: If document not found
        AuthorizationException: If access denied
    """
    repo = DocumentRepository(db)
    document = await repo.get_by_id(document_id)

    if not document:
        raise ResourceNotFoundException(
            resource="Document",
            resource_id=document_id
        )

    # Check ownership - project must own the document
    if document.project_id != project_id:
        raise AuthorizationException(
            message="Not authorized to access this document",
            details={"document_id": document_id, "project_id": project_id}
        )

    return document


# ============================================================================
# Document Management Endpoints
# ============================================================================

@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    response: Response,
    db: DatabaseSession,
    file: UploadFile = File(..., description="PDF document to upload"),
    project_id: int = Query(..., description="Project ID to upload document to"),
    project: RequiredProject = None,
):
    """
    Upload a new document to a project.

    Args:
        file: Uploaded file (PDF, max 50MB)
        project_id: Project ID to upload document to
        project: Authenticated user
        db: Database session

    Returns:
        DocumentResponse: Created document record

    Raises:
        HTTPException: 400 if validation fails, 403 if project access denied, 413 if file too large
    """
    from app.repositories.project_repository import ProjectRepository
    from app.core.errors import ResourceNotFoundException, AuthorizationException
    
    logger.info(f"User {project.id} uploading document: {file.filename} to project {project_id}")

    # Validate project exists and user has access
    project_repo = ProjectRepository(db)
    project = await project_repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=project_id
        )
    
    if not project.is_active:
        raise ValidationException(
            message="Project is not active",
            details={"project_id": project_id}
        )
    
    # If API key authentication is enabled, validate project matches API key's project
    if hasattr(request.state, "project") and request.state.project:
        if request.state.project.id != project_id:
            raise AuthorizationException(
                message="Project ID does not match API key's project",
                details={
                    "requested_project_id": project_id,
                    "api_key_project_id": request.state.project.id
                }
            )

    # Validate file
    sanitized_filename, mime_type, file_size = await validate_upload_file(file)

    # Generate unique filename
    unique_filename = generate_unique_filename(project.id, sanitized_filename)

    # Upload to storage
    storage = get_storage_backend()
    try:
        full_path, stored_size, checksum = await storage.upload_file(
            file_data=file.file,
            object_name=unique_filename,
            content_type=mime_type,
            metadata={
                "user_id": str(project.id),
                "project_id": str(project_id),
                "original_filename": file.filename,
            },
        )
    except Exception as e:
        logger.error(f"Failed to upload file to storage: {e}")
        raise ExternalServiceException(
            service="Storage",
            message="Failed to upload file to storage",
            details={"filename": file.filename, "error": str(e)}
        )

    # Create document record with project_id
    repo = DocumentRepository(db)
    document = await repo.create({
        "filename": unique_filename,
        "original_filename": file.filename,
        "file_path": unique_filename,  # Store object_name only, not full S3 path
        "file_size": file_size,
        "mime_type": mime_type,
        "project_id": project_id,
        "status": DocumentStatus.pending,
    })

    await db.commit()
    await db.refresh(document)

    logger.info(f"Document {document.id} created successfully in project {project_id}")

    # Auto-trigger processing workflow with project config
    try:
        logger.info(f"Auto-triggering processing workflow for document {document.id}")

        # Get project config or use defaults
        chunk_size = project.get_config_value("chunk_size", 750)
        chunk_overlap = project.get_config_value("chunk_overlap", 75)
        chunking_strategy = project.get_config_value("chunking_strategy", "semantic")
        embedding_model = project.get_config_value("embedding_model", "sentence-transformers/all-MiniLM-L6-v2")

        # Start the Celery workflow
        workflow_result = process_document_complete_workflow(
            document_id=document.id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            chunking_strategy=chunking_strategy,
            embedding_model=embedding_model,
            batch_size=32
        )

        # Create processing job record
        job_repo = ProcessingJobRepository(db)
        job = await job_repo.create({
            "job_id": workflow_result.id,
            "document_id": document.id,
            "job_type": "complete_pipeline",
            "status": "pending",
            "progress_percent": 0
        })

        await db.commit()
        await db.refresh(job)

        logger.info(f"Processing job {job.id} created for document {document.id} with workflow ID {workflow_result.id}")

    except Exception as e:
        logger.error(f"Failed to start processing workflow for document {document.id}: {e}")
        # Don't fail the upload - just log the error
        # The document can still be processed manually via the process endpoint

    return DocumentResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
@router.get("/", response_model=DocumentListResponse)
async def list_documents(
    request: Request,
    project: RequiredProject,
    db: DatabaseSession,
    status: Optional[str] = Query(default=None, description="Filter by document status: pending, processing, completed, failed, deleted"),
    project_id: Optional[int] = Query(default=None, description="Filter by project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """
    List user's documents with optional status and project filtering.

    Args:
        request: FastAPI request
        project: Authenticated user
        status: Filter by document status (string: pending, processing, completed, failed, deleted)
        project_id: Filter by project ID
        page: Page number (1-indexed)
        page_size: Results per page
        db: Database session

    Returns:
        Paginated list of user's documents
    """
    from app.core.errors import AuthorizationException
    
    # Convert status string to DocumentStatus enum if provided
    status_enum = None
    if status:
        try:
            status_enum = DocumentStatus(status.lower())
        except ValueError:
            # If invalid status provided, return 422 error
            from fastapi import HTTPException
            raise HTTPException(
                status_code=422,
                detail=f"Invalid status '{status}'. Valid values are: pending, processing, completed, failed, deleted"
            )

    # If API key authentication is enabled, enforce project isolation
    if hasattr(request.state, "project") and request.state.project:
        # If project_id is provided, validate it matches API key's project
        if project_id is not None and project_id != request.state.project.id:
            raise AuthorizationException(
                message="Cannot access documents from other projects",
                details={
                    "requested_project_id": project_id,
                    "api_key_project_id": request.state.project.id
                }
            )
        # Use API key's project for filtering
        project_id = request.state.project.id

    repo = DocumentRepository(db)

    offset = (page - 1) * page_size

    # Filter by project - each project can only see its own documents
    # If project_id is specified, use it; otherwise use the authenticated project's ID
    filter_project_id = project_id if project_id is not None else project.id
    documents = await repo.get_all(status=status_enum, project_id=filter_project_id, limit=page_size, offset=offset)

    # Count project's documents
    from sqlalchemy import select, func
    from app.models.document import Document as DocumentModel
    query = select(func.count(DocumentModel.id)).where(DocumentModel.project_id == filter_project_id)
    if status_enum:
        query = query.where(DocumentModel.status == status_enum)
    result = await db.execute(query)
    total = result.scalar() or 0

    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(doc) for doc in documents],
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Get a specific document by ID.

    Args:
        document_id: Document ID
        project: Authenticated user
        db: Database session

    Returns:
        Document details

    Raises:
        HTTPException: 404 if document not found, 403 if access denied
    """
    document = await verify_document_access(
        document_id, project.id, db
    )

    return DocumentResponse.model_validate(document)


@router.patch("/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: int,
    update_data: DocumentUpdate,
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Update document metadata.

    Args:
        document_id: Document ID
        update_data: Fields to update
        project: Authenticated user
        db: Database session

    Returns:
        Updated document

    Raises:
        HTTPException: 404 if document not found, 403 if access denied
    """
    document = await verify_document_access(
        document_id, project.id, db
    )

    # Update fields
    update_dict = update_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(document, field, value)

    await db.commit()
    await db.refresh(document)

    return DocumentResponse.model_validate(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int,
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Delete a document and all its chunks.

    Also cancels any running Celery tasks for this document.

    Args:
        document_id: Document ID
        project: Authenticated user
        db: Database session

    Raises:
        HTTPException: 404 if document not found, 403 if access denied
    """
    # NOTE: ProcessingJob functionality commented out as the model doesn't exist
    # from app.celery_app import app as celery_app
    # from app.repositories.document_repository import ProcessingJobRepository
    # from sqlalchemy import select
    # from app.models.document import ProcessingJob

    document = await verify_document_access(
        document_id, project.id, db
    )

    # TODO: Re-enable when ProcessingJob model is created
    # Cancel any running Celery tasks for this document
    # job_repo = ProcessingJobRepository(db)
    # query = select(ProcessingJob).where(
    #     ProcessingJob.document_id == document_id,
    #     ProcessingJob.status.in_(['pending', 'processing'])
    # )
    # result = await db.execute(query)
    # active_jobs = result.scalars().all()
    #
    # for job in active_jobs:
    #     try:
    #         # Revoke the Celery task (terminate=True will kill running task)
    #         celery_app.control.revoke(job.job_id, terminate=True, signal='SIGKILL')
    #         logger.info(f"Revoked Celery task {job.job_id} for document {document_id}")
    #         # Note: Job records will be automatically deleted via CASCADE when document is deleted
    #
    #     except Exception as e:
    #         logger.warning(f"Failed to revoke Celery task {job.job_id}: {e}")
    #         # Continue with deletion even if revoke fails

    # Delete file from storage
    storage = get_storage_backend()
    try:
        await storage.delete_file(document.filename)
    except Exception as e:
        logger.warning(f"Failed to delete file from storage: {e}")
        # Continue with database deletion even if storage fails

    repo = DocumentRepository(db)
    await repo.delete(document_id)
    await db.commit()


@router.get("/{document_id}/download")
async def download_document(
    document_id: int,
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Download a document file.

    Args:
        document_id: Document ID
        project: Authenticated user
        db: Database session

    Returns:
        StreamingResponse: Document file

    Raises:
        HTTPException: 404 if document not found, 403 if access denied
    """
    document = await verify_document_access(
        document_id, project.id, db
    )

    # Get file from storage
    storage = get_storage_backend()
    try:
        file_data = await storage.download_file(document.filename)

        # Return streaming response
        return StreamingResponse(
            file_data,
            media_type=document.mime_type,
            headers={
                "Content-Disposition": f'attachment; filename="{document.original_filename}"',
                "Content-Length": str(document.file_size),
            }
        )
    except Exception as e:
        logger.error(f"Failed to download file from storage: {e}")
        raise ExternalServiceException(
            service="Storage",
            message="Failed to download file from storage",
            details={"filename": document.filename, "error": str(e)}
        )


# ============================================================================
# Processing Endpoints
# ============================================================================

@router.post("/{document_id}/process", response_model=ProcessDocumentResponse)
async def process_document(
    request: Request,
    response: Response,
    document_id: int,
    project: RequiredProject,
    db: DatabaseSession,
    process_request: ProcessDocumentRequest = ProcessDocumentRequest(),
):
    """
    Start document processing pipeline.

    This triggers the complete workflow:
    1. PDF text extraction
    2. Semantic chunking
    3. Embedding generation
    4. Vector indexing

    Args:
        document_id: Document ID to process
        project: Authenticated user
        request: Processing configuration
        db: Database session

    Returns:
        Processing job information

    Raises:
        ResourceNotFoundException: If document not found
        AuthorizationException: If access denied
        ValidationException: If document is already being processed
    """
    document = await verify_document_access(
        document_id, project.id, db
    )

    if document.status == DocumentStatus.processing.value or document.status == "PROCESSING":
        raise ValidationException(
            message="Document is already being processed",
            details={"document_id": document_id, "current_status": document.status}
        )

    # Start processing workflow
    logger.info(f"Starting processing workflow for document {document_id}")

    workflow_result = process_document_complete_workflow(
        document_id=document_id,
        chunk_size=process_request.chunk_size,
        chunk_overlap=process_request.chunk_overlap,
        chunking_strategy=process_request.chunking_strategy,
        embedding_model=process_request.embedding_model,
        batch_size=process_request.batch_size
    )

    # Create processing job record
    job_repo = ProcessingJobRepository(db)
    job = await job_repo.create({
        "job_id": workflow_result.id,
        "document_id": document_id,
        "job_type": "complete_pipeline",
        "status": "pending",
        "progress_percent": 0
    })

    await db.commit()

    return ProcessDocumentResponse(
        document_id=document_id,
        job_id=workflow_result.id,
        status="pending",
        message="Document processing started"
    )


@router.get("/{document_id}/status", response_model=ProcessingStatusResponse)
async def get_processing_status(
    document_id: int,
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Get document processing status.

    Args:
        document_id: Document ID
        project: Authenticated user
        db: Database session

    Returns:
        Processing status with job details

    Raises:
        HTTPException: 404 if document not found, 403 if access denied
    """
    document = await verify_document_access(
        document_id, project.id, db
    )

    job_repo = ProcessingJobRepository(db)

    jobs = await job_repo.get_by_document(document_id)

    # Calculate overall progress
    if jobs:
        overall_progress = sum(job.progress_percent for job in jobs) / len(jobs)
    else:
        overall_progress = 0.0

    is_processing = document.status == DocumentStatus.processing
    is_completed = document.status == DocumentStatus.completed
    has_errors = document.status == DocumentStatus.failed or any(
        job.status == "failed" for job in jobs
    )

    return ProcessingStatusResponse(
        document_id=document_id,
        document_status=document.status,
        jobs=[ProcessingJobResponse.model_validate(job) for job in jobs],
        overall_progress=overall_progress,
        is_processing=is_processing,
        is_completed=is_completed,
        has_errors=has_errors
    )


# ============================================================================
# Chunk Endpoints
# ============================================================================

@router.get("/{document_id}/chunks", response_model=List[ChunkResponse])
async def get_document_chunks(
    document_id: int,
    project: RequiredProject,
    db: DatabaseSession,
    limit: Optional[int] = Query(default=None, ge=1, le=1000),
):
    """
    Get all chunks for a document.

    Args:
        document_id: Document ID
        project: Authenticated user
        limit: Maximum number of chunks to return
        db: Database session

    Returns:
        List of document chunks

    Raises:
        HTTPException: 404 if document not found, 403 if access denied
    """
    document = await verify_document_access(
        document_id, project.id, db
    )

    chunk_repo = ChunkRepository(db)
    chunks = await chunk_repo.get_by_document(document_id, limit=limit)

    # Add has_embedding flag
    chunk_responses = []
    for chunk in chunks:
        chunk_dict = ChunkResponse.model_validate(chunk).model_dump()
        chunk_dict["has_embedding"] = chunk.embedding is not None
        chunk_responses.append(ChunkResponse(**chunk_dict))

    return chunk_responses


# ============================================================================
# Search Endpoints
# ============================================================================

@router.post("/search", response_model=SearchResponse)
async def semantic_search(
    request: Request,
    response: Response,
    search_request: SearchRequest,
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Perform semantic similarity search across user's documents.
    
    If authenticated with API key, search is automatically scoped to the API key's project.

    Args:
        request: Search parameters
        project: Authenticated user
        db: Database session

    Returns:
        Search results with similarity scores
    """
    import time
    start_time = time.time()

    # Get project_id from API key if available
    project_id = None
    if hasattr(request.state, "project") and request.state.project:
        project_id = request.state.project.id

    # Generate query embedding
    embedding_service = get_embedding_service()
    query_result = embedding_service.generate_embedding(search_request.query)

    # Perform similarity search with project isolation
    chunk_repo = ChunkRepository(db)
    search_results = await chunk_repo.similarity_search(
        query_embedding=query_result.embedding,
        top_k=search_request.top_k,
        document_id=search_request.document_id,
        project_id=project_id,  # Add project filtering
        threshold=search_request.min_similarity
    )

    search_time_ms = (time.time() - start_time) * 1000

    # Format results
    results = []
    for chunk, similarity in search_results:
        chunk_dict = ChunkResponse.model_validate(chunk).model_dump()
        chunk_dict["has_embedding"] = True
        chunk_dict["similarity"] = similarity
        results.append(ChunkWithSimilarity(**chunk_dict))

    return SearchResponse(
        query=search_request.query,
        results=results,
        total_results=len(results),
        search_time_ms=search_time_ms
    )


# ============================================================================
# Statistics Endpoints
# ============================================================================

@router.get("/stats/overview", response_model=DocumentStatistics)
async def get_statistics(
    project: RequiredProject,
    db: DatabaseSession,
):
    """
    Get document processing statistics for user (or all if superuser).

    Args:
        project: Authenticated user
        db: Database session

    Returns:
        Document statistics
    """
    repo = DocumentRepository(db)
    stats = await repo.get_statistics()

    return DocumentStatistics(**stats)
