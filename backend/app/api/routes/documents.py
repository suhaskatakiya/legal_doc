"""Document management REST API endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse

from app.api.dependencies import get_current_user_context, get_rag_pipeline
from app.config import settings
from app.ingestion import FileValidationError
from app.pipeline import DocumentRecord, ProcessingJobRecord, RAGPipeline
from app.retrieval import RetrievalAuthContext
from app.security import limiter, upload_rate_limit
from app.schemas import (
    DocumentChunkItem,
    DocumentChunksResponse,
    DocumentDeleteResponse,
    DocumentInfoResponse,
    DocumentListResponse,
    DocumentUploadResponse,
    ErrorResponse,
    ProcessingJobListResponse,
    ProcessingJobResponse,
)

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])


def _to_public_info(record: DocumentRecord) -> DocumentInfoResponse:
    return DocumentInfoResponse(
        document_id=record.document_id,
        filename=record.filename,
        file_type=record.file_type,
        file_size_bytes=record.file_size_bytes,
        total_pages=record.total_pages,
        has_reliable_pagination=record.has_reliable_pagination,
        total_chunks=record.total_chunks,
        is_scanned_pdf=record.is_scanned_pdf,
        ocr_required=record.ocr_required,
        status=record.status,
        source_metadata=record.source_metadata,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Upload and index a legal document (PDF, DOCX, or TXT)",
)
@limiter.limit(upload_rate_limit)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    replace_existing: bool = Query(
        default=False,
        description="Set true to re-index if an identical document already exists for this user.",
    ),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentUploadResponse:
    max_bytes = settings.max_file_size_bytes
    if file.size is not None and file.size > max_bytes:
        raise FileValidationError(
            f"Uploaded file exceeds maximum allowed size of {settings.MAX_FILE_SIZE_MB} MB."
        )

    # Read at most max_bytes + 1 to prevent unbounded memory consumption
    file_bytes = await file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise FileValidationError(
            f"Uploaded file exceeds maximum allowed size of {settings.MAX_FILE_SIZE_MB} MB."
        )

    filename = file.filename or "document.txt"
    result = pipeline.ingest_upload(
        filename,
        file_bytes,
        authorized_user=auth_user,
        replace_existing=replace_existing,
    )
    return DocumentUploadResponse(
        document=_to_public_info(result.document),
        indexing_status=result.document.status,
        chunks_indexed=result.chunks_indexed,
        replaced_existing=result.replaced_existing,
        job_id=result.job_id,
        message=(
            "Document re-indexed successfully."
            if result.replaced_existing
            else "Document uploaded and indexed successfully."
        ),
    )


def _to_job_response(job: ProcessingJobRecord) -> ProcessingJobResponse:
    return ProcessingJobResponse(
        job_id=job.job_id,
        document_id=job.document_id,
        filename=job.filename,
        status=job.status,
        stage=job.stage,
        progress_percent=job.progress_percent,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


@router.get(
    "/jobs",
    response_model=ProcessingJobListResponse,
    summary="List document ingestion processing jobs for the current user",
)
def list_processing_jobs(
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ProcessingJobListResponse:
    jobs = [_to_job_response(j) for j in pipeline.list_processing_jobs(authorized_user=auth_user)]
    return ProcessingJobListResponse(jobs=jobs, total=len(jobs))


@router.get(
    "/jobs/{job_id}",
    response_model=ProcessingJobResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get processing job status by ID for the current user",
)
def get_processing_job(
    job_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> ProcessingJobResponse:
    job = pipeline.get_processing_job(job_id, authorized_user=auth_user)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    return _to_job_response(job)


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List all uploaded documents for the current user",
)
def list_documents(
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentListResponse:
    records = pipeline.list_documents(authorized_user=auth_user)
    items = [_to_public_info(r) for r in records]
    return DocumentListResponse(documents=items, total=len(items))


@router.get(
    "/{document_id}",
    response_model=DocumentInfoResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get metadata for a specific uploaded document",
)
def get_document(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentInfoResponse:
    record = pipeline.get_document(document_id, authorized_user=auth_user)
    return _to_public_info(record)


@router.get(
    "/{document_id}/chunks",
    response_model=DocumentChunksResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="List ordered indexed text chunks for the Document Viewer",
)
def get_document_chunks(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentChunksResponse:
    record, chunks = pipeline.list_document_chunks(document_id, authorized_user=auth_user)
    return DocumentChunksResponse(
        document_id=record.document_id,
        filename=record.filename,
        file_type=record.file_type,
        has_reliable_pagination=record.has_reliable_pagination,
        total_pages=record.total_pages,
        chunks=[
            DocumentChunkItem(
                chunk_id=c.chunk_id,
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                page_locator=c.page_locator,
                paragraph_start=c.paragraph_start,
                paragraph_end=c.paragraph_end,
                section_heading=c.section_heading,
                clause_numbers=c.clause_numbers,
                text=c.text,
                raw_text=c.raw_text,
            )
            for c in chunks
        ],
        total_chunks=len(chunks),
    )


_MEDIA_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
}


@router.get(
    "/{document_id}/download",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Stream or download the original uploaded document safely",
)
def download_document(
    document_id: str,
    download: bool = Query(default=False, description="Set true to force attachment download."),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> FileResponse:
    record, safe_path = pipeline.get_document_download(document_id, authorized_user=auth_user)
    disposition = "attachment" if (download or record.file_type == "docx") else "inline"
    return FileResponse(
        path=safe_path,
        media_type=_MEDIA_TYPES.get(record.file_type, "application/octet-stream"),
        filename=record.filename,
        content_disposition_type=disposition,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete(
    "/{document_id}",
    response_model=DocumentDeleteResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete a document and all its indexed vectors and BM25 entries",
)
def delete_document(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
) -> DocumentDeleteResponse:
    vectors_deleted = pipeline.delete_document(document_id, authorized_user=auth_user)
    return DocumentDeleteResponse(
        document_id=document_id,
        deleted=True,
        vectors_deleted=vectors_deleted,
        message="Document and associated search indexes deleted successfully.",
    )
