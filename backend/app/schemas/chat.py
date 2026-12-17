"""Pydantic API schemas for RAG question answering and conversation history."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.generation.models import (
    DEFAULT_LEGAL_DISCLAIMER,
    Citation,
    ModelMetadata,
    SupportingEvidenceItem,
)


class ChatAskRequest(BaseModel):
    """Request payload for asking a grounded question over uploaded legal documents."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1, max_length=4000)
    document_ids: list[str] | None = None
    conversation_id: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class ChatAskResponse(BaseModel):
    """Structured RAG answer with verified citations, supporting evidence, and legal notice."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    supporting_evidence: list[SupportingEvidenceItem] = Field(default_factory=list)
    insufficient_evidence: bool = False
    conflicting_evidence_detected: bool = False
    unsupported_claims_flagged: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    legal_disclaimer: str = DEFAULT_LEGAL_DISCLAIMER
    model_metadata: ModelMetadata
    conversation_id: str | None = None
    message_id: str | None = None


class ConversationCreateRequest(BaseModel):
    """Request payload to start a new legal document chat conversation."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=120)
    document_ids: list[str] | None = None


class ConversationUpdateRequest(BaseModel):
    """Request payload to rename a conversation title."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=120)


class ChatMessageResponse(BaseModel):
    """Serialized message turn inside a conversation."""

    message_id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation] = Field(default_factory=list)
    supporting_evidence: list[SupportingEvidenceItem] = Field(default_factory=list)
    insufficient_evidence: bool = False
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime


class ConversationSummaryResponse(BaseModel):
    """Summary item for conversation listing."""

    conversation_id: str
    title: str
    document_ids: list[str] = Field(default_factory=list)
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(BaseModel):
    """Full conversation including ordered message history."""

    conversation_id: str
    title: str
    document_ids: list[str] = Field(default_factory=list)
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """List of conversations owned by the authenticated user."""

    conversations: list[ConversationSummaryResponse]
    total: int


class ConversationDeleteResponse(BaseModel):
    """Confirmation of deleted conversation."""

    conversation_id: str
    deleted: bool
    message: str
