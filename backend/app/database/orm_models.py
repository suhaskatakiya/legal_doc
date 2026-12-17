"""SQLAlchemy 2.0 ORM models for all 10 Phase 16 relational tables."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JSONType, TZDateTime


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserORM(Base):
    """Registered application users (Phase 16 + Phase 18 authentication)."""

    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TZDateTime(), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TZDateTime(), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    documents: Mapped[list["DocumentORM"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )
    conversations: Mapped[list["ConversationORM"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )


class DocumentORM(Base):
    """User-owned uploaded legal documents indexed in Qdrant & BM25."""

    __tablename__ = "documents"

    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    total_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    has_reliable_pagination: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_scanned_pdf: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="indexed")
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(TZDateTime(), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TZDateTime(), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    __table_args__ = (
        Index("ix_documents_user_created", "user_id", "created_at"),
        Index("ix_documents_user_sha256", "user_id", "sha256"),
    )

    owner: Mapped["UserORM"] = relationship(back_populates="documents")
    analyses: Mapped[list["AnalysisResultORM"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
    reports: Mapped[list["ReportORM"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class ProcessingJobORM(Base):
    """Ingestion and indexing background/stage status tracking per user upload."""

    __tablename__ = "processing_jobs"

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processing")
    stage: Mapped[str] = mapped_column(String(64), nullable=False, default="validating")
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime(), default=_utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(TZDateTime(), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TZDateTime(), nullable=True)

    __table_args__ = (
        Index("ix_processing_jobs_user_created", "user_id", "created_at"),
    )


class ConversationORM(Base):
    """Multi-turn legal Q&A conversation scoped strictly to one user."""

    __tablename__ = "conversations"

    conversation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="New Legal Chat")
    document_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(TZDateTime(), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TZDateTime(), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "conversation_id", name="uq_conversations_user_conv"),
        Index("ix_conversations_user_updated", "user_id", "updated_at"),
    )

    owner: Mapped["UserORM"] = relationship(back_populates="conversations")
    messages: Mapped[list["MessageORM"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="MessageORM.sequence_index",
        passive_deletes=True,
    )


class MessageORM(Base):
    """Individual user or grounded assistant turn inside a conversation."""

    __tablename__ = "messages"

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    supporting_evidence: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    warnings: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(TZDateTime(), default=_utc_now, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "conversation_id"],
            ["conversations.user_id", "conversations.conversation_id"],
            ondelete="CASCADE",
            name="fk_messages_user_conversation",
        ),
        Index("ix_messages_conv_seq", "conversation_id", "sequence_index"),
    )

    conversation: Mapped["ConversationORM"] = relationship(back_populates="messages")


class AnalysisResultORM(Base):
    """Document-level legal analysis bundle preserving historical version runs."""

    __tablename__ = "analysis_results"

    analysis_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    clause_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    risk_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime(), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TZDateTime(), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "document_id"],
            ["documents.user_id", "documents.document_id"],
            ondelete="CASCADE",
            name="fk_analysis_results_user_document",
        ),
        UniqueConstraint("user_id", "document_id", "version", name="uq_analysis_doc_version"),
        Index("ix_analysis_user_doc_latest", "user_id", "document_id", "is_latest"),
    )

    document: Mapped["DocumentORM"] = relationship(back_populates="analyses")
    clauses: Mapped[list["ExtractedClauseORM"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="ExtractedClauseORM.clause_index",
        passive_deletes=True,
    )
    risk_findings: Mapped[list["RiskFindingORM"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="RiskFindingORM.finding_index",
        passive_deletes=True,
    )


class ExtractedClauseORM(Base):
    """Normalized extracted legal clauses linked to an analysis run and owned document."""

    __tablename__ = "extracted_clauses"

    record_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("analysis_results.analysis_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    clause_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clause_id: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    clause_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_id: Mapped[str] = mapped_column(String(128), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_locator: Mapped[str] = mapped_column(String(128), nullable=False)
    section_heading: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supporting_text: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "document_id"],
            ["documents.user_id", "documents.document_id"],
            ondelete="CASCADE",
            name="fk_extracted_clauses_user_document",
        ),
        UniqueConstraint("analysis_id", "clause_id", name="uq_extracted_clauses_analysis_clause"),
    )

    analysis: Mapped["AnalysisResultORM"] = relationship(back_populates="clauses")


class RiskFindingORM(Base):
    """Normalized legal risk screening findings linked to an analysis run and owned document."""

    __tablename__ = "risk_findings"

    record_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("analysis_results.analysis_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    finding_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    finding_id: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chunk_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_locator: Mapped[str | None] = mapped_column(String(128), nullable=True)
    section_heading: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reason_for_human_review: Mapped[str] = mapped_column(Text, nullable=False)
    questions_for_lawyer: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "document_id"],
            ["documents.user_id", "documents.document_id"],
            ondelete="CASCADE",
            name="fk_risk_findings_user_document",
        ),
        UniqueConstraint("analysis_id", "finding_id", name="uq_risk_findings_analysis_finding"),
    )

    analysis: Mapped["AnalysisResultORM"] = relationship(back_populates="risk_findings")


class ContractComparisonORM(Base):
    """Side-by-side contract comparison strictly between two user-owned documents."""

    __tablename__ = "contract_comparisons"

    comparison_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_a_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    document_a_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_b_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    document_b_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    added_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    removed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    modified_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payment_term_changes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    termination_changes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    responsibility_changes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    other_wording_changes: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    differences: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    rejected_citation_ids: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    warnings: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    legal_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    model_info: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        TZDateTime(), default=_utc_now, nullable=False, index=True
    )

    __table_args__ = (
        UniqueConstraint("user_id", "comparison_id", name="uq_comparisons_user_cmp"),
        ForeignKeyConstraint(
            ["user_id", "document_a_id"],
            ["documents.user_id", "documents.document_id"],
            ondelete="CASCADE",
            name="fk_comparisons_user_doc_a",
        ),
        ForeignKeyConstraint(
            ["user_id", "document_b_id"],
            ["documents.user_id", "documents.document_id"],
            ondelete="CASCADE",
            name="fk_comparisons_user_doc_b",
        ),
    )


class ReportORM(Base):
    """Metadata and file reference for generated downloadable PDF reports."""

    __tablename__ = "reports"

    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    comparison_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("contract_comparisons.comparison_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    report_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    report_type: Mapped[str] = mapped_column(String(32), nullable=False, default="document_analysis")
    created_at: Mapped[datetime] = mapped_column(
        TZDateTime(), default=_utc_now, nullable=False, index=True
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "document_id"],
            ["documents.user_id", "documents.document_id"],
            ondelete="CASCADE",
            name="fk_reports_user_document",
        ),
    )

    document: Mapped["DocumentORM"] = relationship(back_populates="reports")
