"""Pydantic API schemas for document upload, listing, details, and deletion."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DocumentInfoResponse(BaseModel):
    """Public document metadata exposed by API endpoints (excludes internal file paths)."""

    document_id: str
    filename: str
    file_type: Literal["pdf", "docx", "txt"]
    file_size_bytes: int
    total_pages: int
    has_reliable_pagination: bool
    total_chunks: int
    is_scanned_pdf: bool
    ocr_required: bool
    status: Literal["indexed", "failed"]
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    """Response returned after uploading and indexing a legal document."""

    document: DocumentInfoResponse
    indexing_status: str
    chunks_indexed: int
    replaced_existing: bool
    job_id: str | None = None
    message: str


class ProcessingJobResponse(BaseModel):
    """Public ingestion/indexing job status response."""

    job_id: str
    document_id: str | None = None
    filename: str
    status: Literal["queued", "processing", "completed", "failed"]
    stage: str
    progress_percent: int
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ProcessingJobListResponse(BaseModel):
    """Response listing ingestion jobs owned by the authenticated user."""

    jobs: list[ProcessingJobResponse]
    total: int


class DocumentListResponse(BaseModel):
    """Response listing all documents accessible to the authenticated user."""

    documents: list[DocumentInfoResponse]
    total: int


class DocumentDeleteResponse(BaseModel):
    """Response confirming deletion of a document and its indexed vectors."""

    document_id: str
    deleted: bool
    vectors_deleted: int
    message: str


class DocumentChunkItem(BaseModel):
    """Single indexed chunk returned for the Document Viewer."""

    chunk_id: str
    chunk_index: int
    page_number: int | None = None
    page_locator: str
    paragraph_start: int = 1
    paragraph_end: int = 1
    section_heading: str | None = None
    clause_numbers: list[str] = Field(default_factory=list)
    text: str
    raw_text: str


class DocumentChunksResponse(BaseModel):
    """Ordered list of chunks belonging to a single user-owned document."""

    document_id: str
    filename: str
    file_type: Literal["pdf", "docx", "txt"]
    has_reliable_pagination: bool
    total_pages: int
    chunks: list[DocumentChunkItem]
    total_chunks: int


class ErrorResponse(BaseModel):
    """Standardized safe error payload without stack traces or internal paths."""

    detail: str
    error_code: str
