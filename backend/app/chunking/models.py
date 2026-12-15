"""Pydantic models for legal-aware document chunks and batch chunking results."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChunkMetadata(BaseModel):
    """Metadata attached to every document chunk for retrieval and citation."""

    document_id: str
    filename: str
    file_type: Literal["pdf", "docx", "txt"]
    chunk_id: str
    chunk_index: int = Field(..., ge=0)
    page_number: int | None = Field(default=None, ge=1)
    page_numbers: list[int] = Field(default_factory=list)
    page_locator: str
    paragraph_start: int = Field(..., ge=1)
    paragraph_end: int = Field(..., ge=1)
    section_heading: str | None = None
    clause_numbers: list[str] = Field(default_factory=list)
    char_count: int = Field(..., ge=0)
    word_count: int = Field(..., ge=0)


class DocumentChunk(BaseModel):
    """A single RAG-ready text chunk with full citation metadata and source text."""

    text: str
    raw_text: str
    metadata: ChunkMetadata

    def to_payload(self) -> dict[str, Any]:
        """Serialize chunk text and metadata for vector DB and BM25 indexing."""
        return {
            "text": self.text,
            "raw_text": self.raw_text,
            **self.metadata.model_dump(),
        }


class ChunkingResult(BaseModel):
    """Aggregated chunking output across one or more documents."""

    chunks: list[DocumentChunk] = Field(default_factory=list)
    document_chunk_counts: dict[str, int] = Field(default_factory=dict)

    @property
    def total_chunks(self) -> int:
        return len(self.chunks)
