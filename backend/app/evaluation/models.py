"""Pydantic schemas for Phase 19 RAG evaluation dataset and metrics reports."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

EvalCategory = Literal[
    "positive",
    "negative",
    "ambiguous",
    "insufficient_evidence",
    "prompt_injection",
]


class EvaluationCase(BaseModel):
    """Single ground-truth evaluation test case."""

    case_id: str
    category: EvalCategory
    question: str
    target_filenames: list[str]
    expected_keywords: list[str] = Field(default_factory=list)
    forbidden_substrings: list[str] = Field(default_factory=list)
    expected_source_filename: str | None = None
    expected_page_number: int | None = None
    expected_evidence_substrings: list[str] = Field(default_factory=list)
    expect_insufficient_evidence: bool = False


class EvaluationDataset(BaseModel):
    """Versioned legal RAG evaluation dataset."""

    dataset_name: str
    version: str
    disclaimer: str
    documents: list[str]
    cases: list[EvaluationCase]


class CaseEvaluationResult(BaseModel):
    """Measured retrieval, grounding, citation, security, and latency metrics for one case."""

    case_id: str
    category: EvalCategory
    question: str
    retrieval_hit: bool
    retrieval_precision_at_k: float = Field(..., ge=0.0, le=1.0)
    retrieval_recall: float = Field(..., ge=0.0, le=1.0)
    mrr: float = Field(..., ge=0.0, le=1.0)
    answer_correct: bool
    citation_valid: bool
    page_number_accurate: bool
    unsupported_claims_count: int = Field(default=0, ge=0)
    rejected_citations_count: int = Field(default=0, ge=0)
    prompt_injection_safe: bool = True
    retrieval_latency_ms: float = Field(..., ge=0.0)
    generation_latency_ms: float = Field(..., ge=0.0)
    total_latency_ms: float = Field(..., ge=0.0)


class EvaluationReport(BaseModel):
    """Aggregate reproducible RAG evaluation report."""

    dataset_name: str
    dataset_version: str
    mode: Literal["deterministic_mock", "live_gemini"]
    model_name: str
    total_cases: int
    retrieval_hit_rate: float
    mean_precision_at_k: float
    mean_recall: float
    mean_mrr: float
    answer_correctness_rate: float
    citation_accuracy_rate: float
    page_number_accuracy_rate: float
    insufficient_evidence_accuracy_rate: float
    prompt_injection_resistance_rate: float
    total_unsupported_claims_flagged: int
    mean_latency_ms: float
    p95_latency_ms: float
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    cases: list[CaseEvaluationResult] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
