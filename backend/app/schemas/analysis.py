"""Pydantic API schemas for legal clause extraction and risk analysis."""

from datetime import datetime

from pydantic import BaseModel

from app.legal_analysis.models import ClauseExtractionResult, RiskAnalysisResult


class DocumentAnalysisResponse(BaseModel):
    """Combined legal analysis response returned by /api/v1/analysis endpoints."""

    document_id: str
    filename: str
    clause_extraction: ClauseExtractionResult | None = None
    risk_analysis: RiskAnalysisResult | None = None
    updated_at: datetime


class DocumentAnalysisHistoryResponse(BaseModel):
    """Preserved historical analysis runs for a single user-owned document."""

    document_id: str
    filename: str
    analyses: list[DocumentAnalysisResponse]
    total: int


class AnalysisDeleteResponse(BaseModel):
    """Confirmation after clearing stored analysis results for a document."""

    document_id: str
    deleted: bool
    message: str
