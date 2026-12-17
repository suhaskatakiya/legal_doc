"""Pydantic API schemas for Phase 15 PDF report generation and listing."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ReportGenerateRequest(BaseModel):
    """Optional parameters when generating a PDF report for an analyzed document."""

    model_config = ConfigDict(extra="forbid")

    include_clauses: bool = True
    include_risks: bool = True
    comparison_id: str | None = None
    force_refresh_analysis: bool = False


class ReportMetadataResponse(BaseModel):
    """Public metadata for a generated PDF report (excludes internal filesystem paths)."""

    report_id: str
    document_id: str
    filename: str
    report_filename: str
    file_size_bytes: int
    report_type: Literal["document_analysis", "comparison"]
    comparison_id: str | None = None
    download_url: str
    created_at: datetime


class ReportListResponse(BaseModel):
    """List of PDF reports owned by the authenticated user."""

    reports: list[ReportMetadataResponse]
    total: int


class ReportDeleteResponse(BaseModel):
    """Confirmation of deleted PDF report."""

    report_id: str
    deleted: bool
    message: str
