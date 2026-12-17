"""Structured response schemas for grounded legal answer generation."""

from pydantic import BaseModel, Field


DEFAULT_LEGAL_DISCLAIMER = (
    "This AI-generated analysis is provided for informational review only and does not "
    "constitute formal legal advice or establish an attorney-client relationship. "
    "Consult a qualified attorney before making legal decisions."
)


class Citation(BaseModel):
    """Verifiable citation traceable to a single retrieved document chunk."""

    source_id: str
    document_id: str
    filename: str
    chunk_id: str
    page_number: int | None = None
    page_locator: str
    section_heading: str | None = None
    supporting_text: str


class SupportingEvidenceItem(BaseModel):
    """Supporting retrieved passage supplied to the model as untrusted evidence."""

    source_id: str
    document_id: str
    filename: str
    chunk_id: str
    page_number: int | None = None
    page_locator: str
    section_heading: str | None = None
    excerpt: str
    retrieval_score: float | None = None


class ModelMetadata(BaseModel):
    """Non-sensitive LLM execution metadata for observability and API responses."""

    provider: str = "google_gemini"
    model_name: str
    temperature: float
    max_output_tokens: int
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float | None = None


class LLMGenerationResult(BaseModel):
    """Provider-agnostic text generation result returned by BaseLLMClient implementations."""

    raw_text: str
    provider: str
    model_name: str
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float | None = None


class GeneratedAnswerResponse(BaseModel):
    """Structured, grounded RAG answer payload reusable by FastAPI endpoints."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    supporting_evidence: list[SupportingEvidenceItem] = Field(default_factory=list)
    insufficient_evidence: bool = False
    conflicting_evidence_detected: bool = False
    unsupported_claims_flagged: list[str] = Field(default_factory=list)
    rejected_citation_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    legal_disclaimer: str = DEFAULT_LEGAL_DISCLAIMER
    model_info: ModelMetadata
