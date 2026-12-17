"""Pydantic models for pipeline document records and ingestion orchestration results."""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class DocumentRecord(BaseModel):
    """Persisted document metadata record scoped strictly to a user."""

    document_id: str
    user_id: str
    filename: str
    stored_path: str
    file_type: Literal["pdf", "docx", "txt"]
    file_size_bytes: int = Field(..., ge=0)
    sha256: str
    total_pages: int = Field(..., ge=1)
    has_reliable_pagination: bool = True
    total_chunks: int = Field(..., ge=0)
    is_scanned_pdf: bool = False
    ocr_required: bool = False
    status: Literal["indexed", "failed"] = "indexed"
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class IngestionPipelineResult(BaseModel):
    """Result returned after running the full document ingestion and indexing pipeline."""

    document: DocumentRecord
    chunks_indexed: int = Field(..., ge=0)
    replaced_existing: bool = False
    job_id: str | None = None


class ProcessingJobRecord(BaseModel):
    """Tracks document ingestion/indexing stages and errors per user upload."""

    job_id: str
    user_id: str
    document_id: str | None = None
    filename: str
    status: Literal["queued", "processing", "completed", "failed"] = "processing"
    stage: str = "validating"
    progress_percent: int = Field(default=0, ge=0, le=100)
    error_message: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: datetime | None = None
    completed_at: datetime | None = None
