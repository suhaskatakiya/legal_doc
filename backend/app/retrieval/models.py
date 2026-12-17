"""Pydantic models for retrieval authorization, metadata filters, and retrieved evidence."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RetrievalAuthContext(BaseModel):
    """Server-verified authorization context for user-isolated retrieval."""

    user_id: str
    verified_by_server: bool = False


class RetrievalFilters(BaseModel):
    """Client-safe metadata filters; user_id is forbidden here to prevent client spoofing."""

    model_config = ConfigDict(extra="forbid")

    document_ids: list[str] | None = None
    filenames: list[str] | None = None
    file_types: list[Literal["pdf", "docx", "txt"]] | None = None
    page_numbers: list[int] | None = None
    section_headings: list[str] | None = None


class RetrievedChunk(BaseModel):
    """Retrieved legal document chunk treated as untrusted evidence with provenance metadata."""

    point_id: str
    chunk_id: str
    document_id: str
    user_id: str
    text: str
    raw_text: str = ""
    filename: str
    file_type: str
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    page_locator: str
    paragraph_start: int = Field(default=1, ge=1)
    paragraph_end: int = Field(default=1, ge=1)
    section_heading: str | None = None
    clause_numbers: list[str] = Field(default_factory=list)
    chunk_index: int = Field(default=0, ge=0)
    retrieval_method: Literal["semantic", "bm25", "hybrid"]
    score: float
    semantic_score: float | None = None
    semantic_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None
    is_untrusted_evidence: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)
