"""Pydantic models for Phase 12 clause extraction and Phase 13 risk screening."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from app.generation.models import DEFAULT_LEGAL_DISCLAIMER, ModelMetadata

ClauseCategory = Literal[
    "termination",
    "payment",
    "confidentiality",
    "liability",
    "indemnification",
    "intellectual_property",
    "dispute_resolution",
    "governing_law",
    "non_compete",
    "non_disclosure",
]

CLAUSE_CATEGORIES: tuple[ClauseCategory, ...] = (
    "termination",
    "payment",
    "confidentiality",
    "liability",
    "indemnification",
    "intellectual_property",
    "dispute_resolution",
    "governing_law",
    "non_compete",
    "non_disclosure",
)

RiskSeverity = Literal["Low", "Medium", "High"]

RiskCategory = Literal[
    "unfavorable_clause",
    "ambiguous_language",
    "unusual_obligation",
    "potentially_missing_clause",
    "unclear_payment_terms",
    "unusual_termination",
    "liability_concern",
]

RISK_CATEGORIES: tuple[RiskCategory, ...] = (
    "unfavorable_clause",
    "ambiguous_language",
    "unusual_obligation",
    "potentially_missing_clause",
    "unclear_payment_terms",
    "unusual_termination",
    "liability_concern",
)


class ExtractedClause(BaseModel):
    """Single legal clause grounded in a verified document chunk."""

    clause_id: str
    category: ClauseCategory
    title: str
    summary: str
    clause_text: str
    source_id: str
    document_id: str
    filename: str
    chunk_id: str
    page_number: int | None = None
    page_locator: str
    section_heading: str | None = None
    supporting_text: str


class ClauseExtractionResult(BaseModel):
    """Structured result of extracting and categorizing legal clauses from a document."""

    document_id: str
    filename: str
    clauses: list[ExtractedClause] = Field(default_factory=list)
    categories_found: list[ClauseCategory] = Field(default_factory=list)
    categories_not_found: list[ClauseCategory] = Field(default_factory=list)
    rejected_citation_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    legal_disclaimer: str = DEFAULT_LEGAL_DISCLAIMER
    model_info: ModelMetadata
    analyzed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RiskFinding(BaseModel):
    """Single screening finding requiring human/attorney review (never a definitive legal judgment)."""

    finding_id: str
    severity: RiskSeverity
    category: RiskCategory
    title: str
    explanation: str
    supporting_text: str
    source_id: str | None = None
    document_id: str
    filename: str
    chunk_id: str | None = None
    page_number: int | None = None
    page_locator: str | None = None
    section_heading: str | None = None
    reason_for_human_review: str
    questions_for_lawyer: list[str] = Field(..., min_length=1)


class RiskAnalysisResult(BaseModel):
    """Structured risk screening report for a legal document."""

    document_id: str
    filename: str
    overall_screening_note: str
    high_risk_count: int = Field(default=0, ge=0)
    medium_risk_count: int = Field(default=0, ge=0)
    low_risk_count: int = Field(default=0, ge=0)
    findings: list[RiskFinding] = Field(default_factory=list)
    potentially_missing_clauses: list[str] = Field(default_factory=list)
    rejected_citation_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    legal_disclaimer: str = DEFAULT_LEGAL_DISCLAIMER
    model_info: ModelMetadata
    analyzed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DocumentAnalysisBundle(BaseModel):
    """Combined persisted clause extraction and risk analysis results for one document."""

    document_id: str
    user_id: str
    filename: str
    clause_extraction: ClauseExtractionResult | None = None
    risk_analysis: RiskAnalysisResult | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


ComparisonChangeType = Literal["added", "removed", "modified"]

ComparisonFocusArea = Literal[
    "payment_terms",
    "termination_conditions",
    "responsibilities",
    "confidentiality",
    "liability",
    "indemnification",
    "intellectual_property",
    "dispute_resolution",
    "governing_law",
    "non_compete",
    "other_wording",
]

COMPARISON_FOCUS_AREAS: tuple[ComparisonFocusArea, ...] = (
    "payment_terms",
    "termination_conditions",
    "responsibilities",
    "confidentiality",
    "liability",
    "indemnification",
    "intellectual_property",
    "dispute_resolution",
    "governing_law",
    "non_compete",
    "other_wording",
)


class ContractSourceEvidence(BaseModel):
    """Verified source evidence from one of the two compared contracts."""

    source_id: str
    document_id: str
    filename: str
    chunk_id: str
    page_number: int | None = None
    page_locator: str
    section_heading: str | None = None
    supporting_text: str


class ClauseComparisonItem(BaseModel):
    """Side-by-side clause or term difference between Contract A and Contract B."""

    diff_id: str
    change_type: ComparisonChangeType
    focus_area: ComparisonFocusArea
    title: str
    observed_difference: str
    ai_interpretation: str
    contract_a_text: str | None = None
    contract_b_text: str | None = None
    contract_a_evidence: ContractSourceEvidence | None = None
    contract_b_evidence: ContractSourceEvidence | None = None


class ContractComparisonResult(BaseModel):
    """Complete structured side-by-side comparison between two user-owned contracts."""

    comparison_id: str
    user_id: str
    document_a_id: str
    document_a_filename: str
    document_b_id: str
    document_b_filename: str
    summary: str
    added_count: int = Field(default=0, ge=0)
    removed_count: int = Field(default=0, ge=0)
    modified_count: int = Field(default=0, ge=0)
    payment_term_changes: list[str] = Field(default_factory=list)
    termination_changes: list[str] = Field(default_factory=list)
    responsibility_changes: list[str] = Field(default_factory=list)
    other_wording_changes: list[str] = Field(default_factory=list)
    differences: list[ClauseComparisonItem] = Field(default_factory=list)
    rejected_citation_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    legal_disclaimer: str = DEFAULT_LEGAL_DISCLAIMER
    model_info: ModelMetadata
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
