"""Pydantic models for extracted document pages, metadata, and batch results."""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class ExtractedPage(BaseModel):
    """Represents text and metadata extracted from a single document page."""

    page_number: int = Field(..., ge=1)
    text: str = ""
    char_count: int = Field(default=0, ge=0)
    word_count: int = Field(default=0, ge=0)
    has_images: bool = False
    image_count: int = Field(default=0, ge=0)
    is_scanned_likely: bool = False
    extraction_method: Literal["native_text", "ocr"] = "native_text"


class DocumentMetadata(BaseModel):
    """Document-level metadata preserved through the RAG pipeline."""

    filename: str
    file_path: str
    file_type: Literal["pdf", "docx", "txt"]
    file_size_bytes: int = Field(..., ge=0)
    sha256: str
    total_pages: int = Field(..., ge=1)
    has_reliable_pagination: bool = True
    total_chars: int = Field(default=0, ge=0)
    total_words: int = Field(default=0, ge=0)
    is_scanned_pdf: bool = False
    ocr_required: bool = False
    scanned_pages: list[int] = Field(default_factory=list)
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class IngestedDocument(BaseModel):
    """Complete result of ingesting a single legal document."""

    metadata: DocumentMetadata
    pages: list[ExtractedPage]

    @property
    def full_text(self) -> str:
        """Join all page texts in order."""
        return "\n\n".join(page.text for page in self.pages if page.text)


class FailedDocument(BaseModel):
    """Represents a document that failed during batch ingestion."""

    file_path: str
    error_type: str
    error_message: str


class BatchIngestionResult(BaseModel):
    """Aggregated result for multi-document ingestion."""

    succeeded: list[IngestedDocument] = Field(default_factory=list)
    failed: list[FailedDocument] = Field(default_factory=list)

    @property
    def total_processed(self) -> int:
        return len(self.succeeded) + len(self.failed)
