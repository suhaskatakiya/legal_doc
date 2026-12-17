"""Pydantic models for generated PDF analysis reports."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class ReportRecord(BaseModel):
    """Persisted metadata for a generated PDF analysis report scoped to a user."""

    report_id: str
    user_id: str
    document_id: str
    filename: str
    report_filename: str
    stored_path: str
    file_size_bytes: int = Field(..., ge=0)
    report_type: Literal["document_analysis", "comparison"] = "document_analysis"
    comparison_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
