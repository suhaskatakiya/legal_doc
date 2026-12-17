"""Pydantic API schemas for Phase 14 two-contract comparison."""

from pydantic import BaseModel, ConfigDict

from app.legal_analysis.models import ContractComparisonResult


class ContractCompareRequest(BaseModel):
    """Request payload to compare two uploaded user-owned legal documents."""

    model_config = ConfigDict(extra="forbid")

    document_a_id: str
    document_b_id: str


class ComparisonListResponse(BaseModel):
    """List of saved contract comparisons for the authenticated user."""

    comparisons: list[ContractComparisonResult]
    total: int


class ComparisonDeleteResponse(BaseModel):
    """Confirmation of deleted contract comparison."""

    comparison_id: str
    deleted: bool
    message: str
