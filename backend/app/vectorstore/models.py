"""Pydantic models for Qdrant search results and upsert summaries."""

from typing import Any

from pydantic import BaseModel, Field


class VectorSearchResult(BaseModel):
    """Single retrieved chunk with similarity score and full source citation metadata."""

    point_id: str
    chunk_id: str
    document_id: str
    user_id: str
    score: float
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
    metadata: dict[str, Any] = Field(default_factory=dict)


class UpsertResult(BaseModel):
    """Summary returned after storing document chunks in Qdrant."""

    user_id: str
    document_ids: list[str]
    collection_name: str
    points_upserted: int = Field(..., ge=0)
    point_ids: list[str] = Field(default_factory=list)
    replaced_existing: bool = False
