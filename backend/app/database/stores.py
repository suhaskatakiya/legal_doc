"""SQLAlchemy repository implementations for Phases 10-15 stores."""

import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import desc, func, select, update

from app.config import settings
from app.database.orm_models import (
    AnalysisResultORM,
    ContractComparisonORM,
    ConversationORM,
    DocumentORM,
    ExtractedClauseORM,
    MessageORM,
    ProcessingJobORM,
    ReportORM,
    RiskFindingORM,
)
from app.database.session import DatabaseManager
from app.generation.models import (
    DEFAULT_LEGAL_DISCLAIMER,
    Citation,
    GeneratedAnswerResponse,
    ModelMetadata,
    SupportingEvidenceItem,
)
from app.legal_analysis.models import (
    ClauseComparisonItem,
    ClauseExtractionResult,
    ContractComparisonResult,
    DocumentAnalysisBundle,
    ExtractedClause,
    RiskAnalysisResult,
    RiskFinding,
)
from app.pipeline.conversation_store import ChatMessage, ConversationRecord
from app.pipeline.models import DocumentRecord, ProcessingJobRecord
from app.reports.exceptions import ReportNotFoundError
from app.reports.models import ReportRecord
from app.security.guards import (
    redact_secrets,
    safe_join_directory,
    validate_identifier,
    validate_path_within,
)


def _doc_from_orm(row: DocumentORM) -> DocumentRecord:
    return DocumentRecord(
        document_id=row.document_id,
        user_id=row.user_id,
        filename=row.filename,
        stored_path=row.stored_path,
        file_type=row.file_type,  # type: ignore[arg-type]
        file_size_bytes=row.file_size_bytes,
        sha256=row.sha256,
        total_pages=row.total_pages,
        has_reliable_pagination=row.has_reliable_pagination,
        total_chunks=row.total_chunks,
        is_scanned_pdf=row.is_scanned_pdf,
        ocr_required=row.ocr_required,
        status=row.status,  # type: ignore[arg-type]
        source_metadata=dict(row.source_metadata or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SQLDocumentStore:
    """SQLAlchemy document repository preserving safe user-scoped disk storage."""

    def __init__(
        self,
        db: DatabaseManager,
        *,
        upload_dir: Path | str | None = None,
    ) -> None:
        self.db = db
        self.upload_dir = (
            settings.resolve_path(Path(upload_dir))
            if upload_dir is not None
            else settings.resolve_path(settings.UPLOAD_DIR)
        )
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def allocate_upload_path(self, user_id: str, filename: str, *, prefix: str = "") -> Path:
        safe_user = validate_identifier(user_id, field_name="user_id")
        user_dir = (self.upload_dir / safe_user).resolve()
        user_dir.mkdir(parents=True, exist_ok=True)
        target_name = f"{prefix}_{filename}" if prefix else filename
        return safe_join_directory(user_dir, target_name)

    def remove_file_safely(self, file_path: str | Path) -> None:
        path = Path(file_path)
        if not path.exists():
            return
        validated = validate_path_within(path, allowed_root=self.upload_dir)
        if validated.is_file():
            validated.unlink(missing_ok=True)

    def save_record(self, record: DocumentRecord) -> DocumentRecord:
        safe_user = validate_identifier(record.user_id, field_name="user_id")
        safe_doc = validate_identifier(record.document_id, field_name="document_id")
        with self.db.session_scope() as session:
            existing = session.get(DocumentORM, (safe_user, safe_doc))
            if existing is None:
                row = DocumentORM(
                    user_id=safe_user,
                    document_id=safe_doc,
                    filename=record.filename,
                    stored_path=record.stored_path,
                    file_type=record.file_type,
                    file_size_bytes=record.file_size_bytes,
                    sha256=record.sha256,
                    total_pages=record.total_pages,
                    has_reliable_pagination=record.has_reliable_pagination,
                    total_chunks=record.total_chunks,
                    is_scanned_pdf=record.is_scanned_pdf,
                    ocr_required=record.ocr_required,
                    status=record.status,
                    source_metadata=dict(record.source_metadata),
                    created_at=record.created_at,
                    updated_at=record.updated_at,
                )
                session.add(row)
            else:
                existing.filename = record.filename
                existing.stored_path = record.stored_path
                existing.file_type = record.file_type
                existing.file_size_bytes = record.file_size_bytes
                existing.sha256 = record.sha256
                existing.total_pages = record.total_pages
                existing.has_reliable_pagination = record.has_reliable_pagination
                existing.total_chunks = record.total_chunks
                existing.is_scanned_pdf = record.is_scanned_pdf
                existing.ocr_required = record.ocr_required
                existing.status = record.status
                existing.source_metadata = dict(record.source_metadata)
                existing.updated_at = record.updated_at
                row = existing
            session.flush()
            return _doc_from_orm(row)

    def get_record(self, document_id: str, *, user_id: str) -> DocumentRecord | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        with self.db.session_scope() as session:
            row = session.get(DocumentORM, (safe_user, safe_doc))
            return _doc_from_orm(row) if row else None

    def list_records(self, *, user_id: str) -> list[DocumentRecord]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(DocumentORM)
                .where(DocumentORM.user_id == safe_user)
                .order_by(desc(DocumentORM.created_at))
            ).all()
            return [_doc_from_orm(r) for r in rows]

    def delete_record(self, document_id: str, *, user_id: str) -> DocumentRecord | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        with self.db.session_scope() as session:
            row = session.get(DocumentORM, (safe_user, safe_doc))
            if row is None:
                return None
            record = _doc_from_orm(row)
            session.execute(
                update(ProcessingJobORM)
                .where(
                    ProcessingJobORM.user_id == safe_user,
                    ProcessingJobORM.document_id == safe_doc,
                )
                .values(document_id=None)
            )
            session.delete(row)
            session.flush()
            return record


class SQLProcessingJobStore:
    """SQLAlchemy repository for upload ingestion & indexing stage status."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _to_record(row: ProcessingJobORM) -> ProcessingJobRecord:
        return ProcessingJobRecord(
            job_id=row.job_id,
            user_id=row.user_id,
            document_id=row.document_id,
            filename=row.filename,
            status=row.status,  # type: ignore[arg-type]
            stage=row.stage,
            progress_percent=row.progress_percent,
            error_message=row.error_message,
            created_at=row.created_at,
            started_at=row.started_at,
            completed_at=row.completed_at,
        )

    def create_job(self, *, user_id: str, filename: str) -> ProcessingJobRecord:
        safe_user = validate_identifier(user_id, field_name="user_id")
        now = datetime.now(timezone.utc)
        job_id = f"job_{uuid.uuid4().hex[:16]}"
        with self.db.session_scope() as session:
            row = ProcessingJobORM(
                job_id=job_id,
                user_id=safe_user,
                document_id=None,
                filename=filename[:255],
                status="processing",
                stage="validating",
                progress_percent=10,
                created_at=now,
                started_at=now,
            )
            session.add(row)
            session.flush()
            return self._to_record(row)

    def update_job(
        self,
        job_id: str,
        *,
        user_id: str,
        status: str | None = None,
        stage: str | None = None,
        progress_percent: int | None = None,
        document_id: str | None = None,
        error_message: str | None = None,
    ) -> ProcessingJobRecord:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_job = validate_identifier(job_id, field_name="job_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ProcessingJobORM).where(
                    ProcessingJobORM.job_id == safe_job,
                    ProcessingJobORM.user_id == safe_user,
                )
            )
            if row is None:
                raise KeyError(safe_job)
            if status is not None:
                row.status = status
                if status in {"completed", "failed"}:
                    row.completed_at = datetime.now(timezone.utc)
            if stage is not None:
                row.stage = stage
            if progress_percent is not None:
                row.progress_percent = max(0, min(100, progress_percent))
            if document_id is not None:
                row.document_id = validate_identifier(document_id, field_name="document_id")
            if error_message is not None:
                row.error_message = redact_secrets(error_message)[:500]
            session.flush()
            return self._to_record(row)

    def get_job(self, job_id: str, *, user_id: str) -> ProcessingJobRecord | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_job = validate_identifier(job_id, field_name="job_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ProcessingJobORM).where(
                    ProcessingJobORM.job_id == safe_job,
                    ProcessingJobORM.user_id == safe_user,
                )
            )
            return self._to_record(row) if row else None

    def list_jobs(self, *, user_id: str) -> list[ProcessingJobRecord]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(ProcessingJobORM)
                .where(ProcessingJobORM.user_id == safe_user)
                .order_by(desc(ProcessingJobORM.created_at))
            ).all()
            return [self._to_record(r) for r in rows]


class SQLConversationStore:
    """SQLAlchemy repository for conversations and ordered messages."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _to_record(row: ConversationORM) -> ConversationRecord:
        messages = [
            ChatMessage(
                message_id=m.message_id,
                role=m.role,  # type: ignore[arg-type]
                content=m.content,
                citations=[Citation.model_validate(c) for c in (m.citations or [])],
                supporting_evidence=[
                    SupportingEvidenceItem.model_validate(e) for e in (m.supporting_evidence or [])
                ],
                insufficient_evidence=m.insufficient_evidence,
                warnings=list(m.warnings or []),
                created_at=m.created_at,
            )
            for m in row.messages
        ]
        return ConversationRecord(
            conversation_id=row.conversation_id,
            user_id=row.user_id,
            title=row.title,
            document_ids=list(row.document_ids or []),
            messages=messages,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def create_conversation(
        self,
        *,
        user_id: str,
        title: str | None = None,
        document_ids: list[str] | None = None,
    ) -> ConversationRecord:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_docs = [
            validate_identifier(doc_id, field_name="document_id")
            for doc_id in (document_ids or [])
        ]
        conv_id = f"conv_{uuid.uuid4().hex[:16]}"
        clean_title = (title or "").strip()[:120] or "New Legal Chat"
        now = datetime.now(timezone.utc)
        with self.db.session_scope() as session:
            row = ConversationORM(
                conversation_id=conv_id,
                user_id=safe_user,
                title=clean_title,
                document_ids=safe_docs,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            return self._to_record(row)

    def get_conversation(
        self, conversation_id: str, *, user_id: str
    ) -> ConversationRecord | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ConversationORM).where(
                    ConversationORM.conversation_id == safe_conv,
                    ConversationORM.user_id == safe_user,
                )
            )
            return self._to_record(row) if row else None

    def list_conversations(self, *, user_id: str) -> list[ConversationRecord]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(ConversationORM)
                .where(ConversationORM.user_id == safe_user)
                .order_by(desc(ConversationORM.updated_at))
            ).all()
            return [self._to_record(r) for r in rows]

    def append_turn(
        self,
        conversation_id: str,
        *,
        user_id: str,
        user_question: str,
        response: GeneratedAnswerResponse,
        document_ids: list[str] | None = None,
    ) -> tuple[ConversationRecord, ChatMessage]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        with self.db.session_scope() as session:
            conv = session.scalar(
                select(ConversationORM).where(
                    ConversationORM.conversation_id == safe_conv,
                    ConversationORM.user_id == safe_user,
                )
            )
            if conv is None:
                raise KeyError(safe_conv)

            current_max_seq = session.scalar(
                select(func.coalesce(func.max(MessageORM.sequence_index), -1)).where(
                    MessageORM.conversation_id == safe_conv
                )
            )
            next_seq = int(current_max_seq if current_max_seq is not None else -1) + 1

            now = datetime.now(timezone.utc)
            user_msg_orm = MessageORM(
                message_id=f"msg_{uuid.uuid4().hex[:12]}",
                conversation_id=safe_conv,
                user_id=safe_user,
                sequence_index=next_seq,
                role="user",
                content=user_question.strip(),
                citations=[],
                supporting_evidence=[],
                insufficient_evidence=False,
                warnings=[],
                created_at=now,
            )
            assistant_time = datetime.now(timezone.utc)
            assistant_msg_orm = MessageORM(
                message_id=f"msg_{uuid.uuid4().hex[:12]}",
                conversation_id=safe_conv,
                user_id=safe_user,
                sequence_index=next_seq + 1,
                role="assistant",
                content=response.answer,
                citations=[c.model_dump(mode="json") for c in response.citations],
                supporting_evidence=[
                    e.model_dump(mode="json") for e in response.supporting_evidence
                ],
                insufficient_evidence=response.insufficient_evidence,
                warnings=list(response.warnings),
                created_at=assistant_time,
            )
            session.add_all([user_msg_orm, assistant_msg_orm])

            if conv.title == "New Legal Chat" and user_question.strip():
                q_preview = user_question.strip()
                conv.title = (q_preview[:60] + "...") if len(q_preview) > 60 else q_preview
            if document_ids is not None:
                conv.document_ids = [
                    validate_identifier(d, field_name="document_id") for d in document_ids
                ]
            conv.updated_at = assistant_time
            session.flush()
            session.refresh(conv)
            record = self._to_record(conv)
            return record, record.messages[-1]

    def update_conversation_title(
        self, conversation_id: str, *, user_id: str, title: str
    ) -> ConversationRecord | None:
        clean_title = (title or "").strip()[:120]
        if not clean_title:
            raise ValueError("Conversation title cannot be empty.")
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ConversationORM).where(
                    ConversationORM.conversation_id == safe_conv,
                    ConversationORM.user_id == safe_user,
                )
            )
            if row is None:
                return None
            row.title = clean_title
            row.updated_at = datetime.now(timezone.utc)
            session.flush()
            session.refresh(row)
            return self._to_record(row)

    def delete_conversation(self, conversation_id: str, *, user_id: str) -> bool:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ConversationORM).where(
                    ConversationORM.conversation_id == safe_conv,
                    ConversationORM.user_id == safe_user,
                )
            )
            if row is None:
                return False
            session.delete(row)
            session.flush()
            return True


class SQLAnalysisStore:
    """
    SQLAlchemy repository normalizing clauses and risk findings into child tables
    while preserving historical analysis runs across refreshes.
    """

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _to_bundle(row: AnalysisResultORM) -> DocumentAnalysisBundle:
        clause_res: ClauseExtractionResult | None = None
        if row.clause_metadata is not None:
            meta = dict(row.clause_metadata)
            clauses = [
                ExtractedClause(
                    clause_id=c.clause_id,
                    category=c.category,  # type: ignore[arg-type]
                    title=c.title,
                    summary=c.summary,
                    clause_text=c.clause_text,
                    source_id=c.source_id,
                    document_id=c.document_id,
                    filename=row.filename,
                    chunk_id=c.chunk_id,
                    page_number=c.page_number,
                    page_locator=c.page_locator,
                    section_heading=c.section_heading,
                    supporting_text=c.supporting_text,
                )
                for c in row.clauses
            ]
            clause_res = ClauseExtractionResult(
                document_id=row.document_id,
                filename=row.filename,
                clauses=clauses,
                categories_found=meta.get("categories_found", []),
                categories_not_found=meta.get("categories_not_found", []),
                rejected_citation_ids=meta.get("rejected_citation_ids", []),
                warnings=meta.get("warnings", []),
                legal_disclaimer=meta.get("legal_disclaimer", DEFAULT_LEGAL_DISCLAIMER),
                model_info=ModelMetadata.model_validate(meta["model_info"]),
                analyzed_at=datetime.fromisoformat(meta["analyzed_at"]),
            )

        risk_res: RiskAnalysisResult | None = None
        if row.risk_metadata is not None:
            rmeta = dict(row.risk_metadata)
            findings = [
                RiskFinding(
                    finding_id=f.finding_id,
                    severity=f.severity,  # type: ignore[arg-type]
                    category=f.category,  # type: ignore[arg-type]
                    title=f.title,
                    explanation=f.explanation,
                    supporting_text=f.supporting_text,
                    source_id=f.source_id,
                    document_id=f.document_id,
                    filename=row.filename,
                    chunk_id=f.chunk_id,
                    page_number=f.page_number,
                    page_locator=f.page_locator,
                    section_heading=f.section_heading,
                    reason_for_human_review=f.reason_for_human_review,
                    questions_for_lawyer=list(f.questions_for_lawyer or []),
                )
                for f in row.risk_findings
            ]
            risk_res = RiskAnalysisResult(
                document_id=row.document_id,
                filename=row.filename,
                overall_screening_note=rmeta.get("overall_screening_note", ""),
                high_risk_count=rmeta.get("high_risk_count", 0),
                medium_risk_count=rmeta.get("medium_risk_count", 0),
                low_risk_count=rmeta.get("low_risk_count", 0),
                findings=findings,
                potentially_missing_clauses=rmeta.get("potentially_missing_clauses", []),
                rejected_citation_ids=rmeta.get("rejected_citation_ids", []),
                warnings=rmeta.get("warnings", []),
                legal_disclaimer=rmeta.get("legal_disclaimer", DEFAULT_LEGAL_DISCLAIMER),
                model_info=ModelMetadata.model_validate(rmeta["model_info"]),
                analyzed_at=datetime.fromisoformat(rmeta["analyzed_at"]),
            )

        return DocumentAnalysisBundle(
            document_id=row.document_id,
            user_id=row.user_id,
            filename=row.filename,
            clause_extraction=clause_res,
            risk_analysis=risk_res,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _build_clause_orms(
        analysis_id: str, user_id: str, document_id: str, result: ClauseExtractionResult
    ) -> list[ExtractedClauseORM]:
        return [
            ExtractedClauseORM(
                record_id=f"rec_{uuid.uuid4().hex[:16]}",
                analysis_id=analysis_id,
                user_id=user_id,
                document_id=document_id,
                clause_index=idx,
                clause_id=c.clause_id,
                category=c.category,
                title=c.title[:255],
                summary=c.summary,
                clause_text=c.clause_text,
                source_id=c.source_id,
                chunk_id=c.chunk_id,
                page_number=c.page_number,
                page_locator=c.page_locator[:128],
                section_heading=c.section_heading[:255] if c.section_heading else None,
                supporting_text=c.supporting_text,
            )
            for idx, c in enumerate(result.clauses)
        ]

    @staticmethod
    def _build_risk_orms(
        analysis_id: str, user_id: str, document_id: str, result: RiskAnalysisResult
    ) -> list[RiskFindingORM]:
        return [
            RiskFindingORM(
                record_id=f"rec_{uuid.uuid4().hex[:16]}",
                analysis_id=analysis_id,
                user_id=user_id,
                document_id=document_id,
                finding_index=idx,
                finding_id=f.finding_id,
                severity=f.severity,
                category=f.category,
                title=f.title[:255],
                explanation=f.explanation,
                supporting_text=f.supporting_text,
                source_id=f.source_id,
                chunk_id=f.chunk_id,
                page_number=f.page_number,
                page_locator=f.page_locator[:128] if f.page_locator else None,
                section_heading=f.section_heading[:255] if f.section_heading else None,
                reason_for_human_review=f.reason_for_human_review,
                questions_for_lawyer=list(f.questions_for_lawyer),
            )
            for idx, f in enumerate(result.findings)
        ]

    def get_bundle(self, document_id: str, *, user_id: str) -> DocumentAnalysisBundle | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(AnalysisResultORM)
                .where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                    AnalysisResultORM.is_latest.is_(True),
                )
                .order_by(desc(AnalysisResultORM.version))
            )
            return self._to_bundle(row) if row else None

    def list_bundle_history(
        self, document_id: str, *, user_id: str
    ) -> list[DocumentAnalysisBundle]:
        """Return all preserved analysis runs (newest first) for a user-owned document."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(AnalysisResultORM)
                .where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                )
                .order_by(desc(AnalysisResultORM.version))
            ).all()
            return [self._to_bundle(r) for r in rows]

    def save_clause_extraction(
        self,
        *,
        user_id: str,
        document_id: str,
        filename: str,
        result: ClauseExtractionResult,
        create_new_version: bool = False,
    ) -> DocumentAnalysisBundle:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        now = datetime.now(timezone.utc)
        clause_meta = {
            "categories_found": list(result.categories_found),
            "categories_not_found": list(result.categories_not_found),
            "rejected_citation_ids": list(result.rejected_citation_ids),
            "warnings": list(result.warnings),
            "legal_disclaimer": result.legal_disclaimer,
            "model_info": result.model_info.model_dump(mode="json"),
            "analyzed_at": result.analyzed_at.isoformat(),
        }
        with self.db.session_scope() as session:
            latest = session.scalar(
                select(AnalysisResultORM)
                .where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                    AnalysisResultORM.is_latest.is_(True),
                )
                .order_by(desc(AnalysisResultORM.version))
            )

            need_new_row = (
                latest is None
                or create_new_version
                or latest.clause_metadata is not None
            )

            if not need_new_row and latest is not None:
                latest.filename = filename
                latest.clause_metadata = clause_meta
                latest.updated_at = now
                latest.clauses.clear()
                session.flush()
                latest.clauses.extend(
                    self._build_clause_orms(latest.analysis_id, safe_user, safe_doc, result)
                )
                session.flush()
                session.refresh(latest)
                return self._to_bundle(latest)

            max_ver = session.scalar(
                select(func.coalesce(func.max(AnalysisResultORM.version), 0)).where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                )
            )
            next_version = int(max_ver or 0) + 1
            session.execute(
                update(AnalysisResultORM)
                .where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                    AnalysisResultORM.is_latest.is_(True),
                )
                .values(is_latest=False)
            )
            analysis_id = f"anl_{uuid.uuid4().hex[:16]}"
            row = AnalysisResultORM(
                analysis_id=analysis_id,
                user_id=safe_user,
                document_id=safe_doc,
                version=next_version,
                is_latest=True,
                filename=filename,
                clause_metadata=clause_meta,
                risk_metadata=None,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            row.clauses.extend(
                self._build_clause_orms(analysis_id, safe_user, safe_doc, result)
            )
            session.flush()
            session.refresh(row)
            return self._to_bundle(row)

    def save_risk_analysis(
        self,
        *,
        user_id: str,
        document_id: str,
        filename: str,
        result: RiskAnalysisResult,
        create_new_version: bool = False,
    ) -> DocumentAnalysisBundle:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        now = datetime.now(timezone.utc)
        risk_meta = {
            "overall_screening_note": result.overall_screening_note,
            "high_risk_count": result.high_risk_count,
            "medium_risk_count": result.medium_risk_count,
            "low_risk_count": result.low_risk_count,
            "potentially_missing_clauses": list(result.potentially_missing_clauses),
            "rejected_citation_ids": list(result.rejected_citation_ids),
            "warnings": list(result.warnings),
            "legal_disclaimer": result.legal_disclaimer,
            "model_info": result.model_info.model_dump(mode="json"),
            "analyzed_at": result.analyzed_at.isoformat(),
        }
        with self.db.session_scope() as session:
            latest = session.scalar(
                select(AnalysisResultORM)
                .where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                    AnalysisResultORM.is_latest.is_(True),
                )
                .order_by(desc(AnalysisResultORM.version))
            )

            need_new_row = (
                latest is None
                or latest.risk_metadata is not None
            )

            if not need_new_row and latest is not None:
                latest.filename = filename
                latest.risk_metadata = risk_meta
                latest.updated_at = now
                latest.risk_findings.clear()
                session.flush()
                latest.risk_findings.extend(
                    self._build_risk_orms(latest.analysis_id, safe_user, safe_doc, result)
                )
                session.flush()
                session.refresh(latest)
                return self._to_bundle(latest)

            max_ver = session.scalar(
                select(func.coalesce(func.max(AnalysisResultORM.version), 0)).where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                )
            )
            next_version = int(max_ver or 0) + 1

            carried_clause_meta = None
            carried_clauses: list[ExtractedClause] = []
            if latest is not None and latest.clause_metadata is not None and create_new_version:
                carried_bundle = self._to_bundle(latest)
                if carried_bundle.clause_extraction is not None:
                    carried_clause_meta = dict(latest.clause_metadata)
                    carried_clauses = list(carried_bundle.clause_extraction.clauses)

            session.execute(
                update(AnalysisResultORM)
                .where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                    AnalysisResultORM.is_latest.is_(True),
                )
                .values(is_latest=False)
            )
            analysis_id = f"anl_{uuid.uuid4().hex[:16]}"
            row = AnalysisResultORM(
                analysis_id=analysis_id,
                user_id=safe_user,
                document_id=safe_doc,
                version=next_version,
                is_latest=True,
                filename=filename,
                clause_metadata=carried_clause_meta,
                risk_metadata=risk_meta,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            if carried_clauses:
                for idx, c in enumerate(carried_clauses):
                    row.clauses.append(
                        ExtractedClauseORM(
                            record_id=f"rec_{uuid.uuid4().hex[:16]}",
                            analysis_id=analysis_id,
                            user_id=safe_user,
                            document_id=safe_doc,
                            clause_index=idx,
                            clause_id=c.clause_id,
                            category=c.category,
                            title=c.title[:255],
                            summary=c.summary,
                            clause_text=c.clause_text,
                            source_id=c.source_id,
                            chunk_id=c.chunk_id,
                            page_number=c.page_number,
                            page_locator=c.page_locator[:128],
                            section_heading=c.section_heading[:255] if c.section_heading else None,
                            supporting_text=c.supporting_text,
                        )
                    )
            row.risk_findings.extend(
                self._build_risk_orms(analysis_id, safe_user, safe_doc, result)
            )
            session.flush()
            session.refresh(row)
            return self._to_bundle(row)

    def delete_bundle(self, document_id: str, *, user_id: str) -> bool:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(AnalysisResultORM).where(
                    AnalysisResultORM.user_id == safe_user,
                    AnalysisResultORM.document_id == safe_doc,
                )
            ).all()
            if not rows:
                return False
            for r in rows:
                session.delete(r)
            session.flush()
            return True


class SQLComparisonStore:
    """SQLAlchemy repository for user-owned contract comparisons."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _to_result(row: ContractComparisonORM) -> ContractComparisonResult:
        return ContractComparisonResult(
            comparison_id=row.comparison_id,
            user_id=row.user_id,
            document_a_id=row.document_a_id,
            document_a_filename=row.document_a_filename,
            document_b_id=row.document_b_id,
            document_b_filename=row.document_b_filename,
            summary=row.summary,
            added_count=row.added_count,
            removed_count=row.removed_count,
            modified_count=row.modified_count,
            payment_term_changes=list(row.payment_term_changes or []),
            termination_changes=list(row.termination_changes or []),
            responsibility_changes=list(row.responsibility_changes or []),
            other_wording_changes=list(row.other_wording_changes or []),
            differences=[
                ClauseComparisonItem.model_validate(d) for d in (row.differences or [])
            ],
            rejected_citation_ids=list(row.rejected_citation_ids or []),
            warnings=list(row.warnings or []),
            legal_disclaimer=row.legal_disclaimer,
            model_info=ModelMetadata.model_validate(row.model_info),
            created_at=row.created_at,
        )

    def save_comparison(self, comparison: ContractComparisonResult) -> ContractComparisonResult:
        safe_user = validate_identifier(comparison.user_id, field_name="user_id")
        safe_cmp = validate_identifier(comparison.comparison_id, field_name="comparison_id")
        safe_doc_a = validate_identifier(comparison.document_a_id, field_name="document_a_id")
        safe_doc_b = validate_identifier(comparison.document_b_id, field_name="document_b_id")
        with self.db.session_scope() as session:
            existing = session.get(ContractComparisonORM, safe_cmp)
            if existing is not None and existing.user_id != safe_user:
                raise KeyError(safe_cmp)
            row = existing or ContractComparisonORM(
                comparison_id=safe_cmp,
                user_id=safe_user,
                document_a_id=safe_doc_a,
                document_a_filename=comparison.document_a_filename,
                document_b_id=safe_doc_b,
                document_b_filename=comparison.document_b_filename,
                summary=comparison.summary,
                added_count=comparison.added_count,
                removed_count=comparison.removed_count,
                modified_count=comparison.modified_count,
                payment_term_changes=list(comparison.payment_term_changes),
                termination_changes=list(comparison.termination_changes),
                responsibility_changes=list(comparison.responsibility_changes),
                other_wording_changes=list(comparison.other_wording_changes),
                differences=[d.model_dump(mode="json") for d in comparison.differences],
                rejected_citation_ids=list(comparison.rejected_citation_ids),
                warnings=list(comparison.warnings),
                legal_disclaimer=comparison.legal_disclaimer,
                model_info=comparison.model_info.model_dump(mode="json"),
                created_at=comparison.created_at,
            )
            if existing is None:
                session.add(row)
            session.flush()
            return self._to_result(row)

    def get_comparison(
        self, comparison_id: str, *, user_id: str
    ) -> ContractComparisonResult | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_cmp = validate_identifier(comparison_id, field_name="comparison_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ContractComparisonORM).where(
                    ContractComparisonORM.comparison_id == safe_cmp,
                    ContractComparisonORM.user_id == safe_user,
                )
            )
            return self._to_result(row) if row else None

    def list_comparisons(self, *, user_id: str) -> list[ContractComparisonResult]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(ContractComparisonORM)
                .where(ContractComparisonORM.user_id == safe_user)
                .order_by(desc(ContractComparisonORM.created_at))
            ).all()
            return [self._to_result(r) for r in rows]

    def delete_comparison(self, comparison_id: str, *, user_id: str) -> bool:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_cmp = validate_identifier(comparison_id, field_name="comparison_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ContractComparisonORM).where(
                    ContractComparisonORM.comparison_id == safe_cmp,
                    ContractComparisonORM.user_id == safe_user,
                )
            )
            if row is None:
                return False
            session.delete(row)
            session.flush()
            return True


class SQLReportStore:
    """SQLAlchemy report metadata repository backed by path-validated local PDF storage."""

    def __init__(
        self,
        db: DatabaseManager,
        *,
        reports_dir: Path | str | None = None,
    ) -> None:
        self.db = db
        self.reports_dir = (
            settings.resolve_path(Path(reports_dir))
            if reports_dir is not None
            else settings.resolve_path(settings.REPORTS_DIR)
        )
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _to_record(row: ReportORM) -> ReportRecord:
        return ReportRecord(
            report_id=row.report_id,
            user_id=row.user_id,
            document_id=row.document_id,
            filename=row.filename,
            report_filename=row.report_filename,
            stored_path=row.stored_path,
            file_size_bytes=row.file_size_bytes,
            report_type=row.report_type,  # type: ignore[arg-type]
            comparison_id=row.comparison_id,
            created_at=row.created_at,
        )

    def _remove_file_safely(self, stored_path: str) -> None:
        try:
            validated = validate_path_within(Path(stored_path), allowed_root=self.reports_dir)
            if validated.exists() and validated.is_file():
                validated.unlink(missing_ok=True)
        except Exception:
            pass

    def save_report_bytes(
        self,
        *,
        user_id: str,
        report_id: str,
        document_id: str,
        source_filename: str,
        report_filename: str,
        pdf_bytes: bytes,
        report_type: str = "document_analysis",
        comparison_id: str | None = None,
    ) -> ReportRecord:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_rep = validate_identifier(report_id, field_name="report_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        safe_cmp = (
            validate_identifier(comparison_id, field_name="comparison_id")
            if comparison_id is not None
            else None
        )

        user_dir = (self.reports_dir / safe_user).resolve()
        user_dir.mkdir(parents=True, exist_ok=True)
        target_path = safe_join_directory(user_dir, f"{safe_rep}_{report_filename}")
        target_path.write_bytes(pdf_bytes)

        now = datetime.now(timezone.utc)
        try:
            with self.db.session_scope() as session:
                if safe_cmp is not None:
                    owned_cmp = session.scalar(
                        select(ContractComparisonORM).where(
                            ContractComparisonORM.comparison_id == safe_cmp,
                            ContractComparisonORM.user_id == safe_user,
                        )
                    )
                    if owned_cmp is None:
                        raise ValueError(
                            f"Comparison '{safe_cmp}' not found for user '{safe_user}'."
                        )
                row = ReportORM(
                    report_id=safe_rep,
                    user_id=safe_user,
                    document_id=safe_doc,
                    comparison_id=safe_cmp,
                    filename=source_filename,
                    report_filename=target_path.name.split("_", 2)[-1]
                    if target_path.name.startswith(f"{safe_rep}_")
                    else target_path.name,
                    stored_path=str(target_path),
                    file_size_bytes=len(pdf_bytes),
                    report_type=report_type,
                    created_at=now,
                )
                session.add(row)
                session.flush()
                return self._to_record(row)
        except Exception:
            self._remove_file_safely(str(target_path))
            raise

    def save_existing_report_record(self, record: ReportRecord) -> ReportRecord:
        """Upsert an already-generated ReportRecord during JSON-to-SQL migration."""
        safe_user = validate_identifier(record.user_id, field_name="user_id")
        safe_rep = validate_identifier(record.report_id, field_name="report_id")
        safe_doc = validate_identifier(record.document_id, field_name="document_id")
        safe_cmp = (
            validate_identifier(record.comparison_id, field_name="comparison_id")
            if record.comparison_id
            else None
        )
        with self.db.session_scope() as session:
            existing = session.get(ReportORM, safe_rep)
            if existing is not None:
                return self._to_record(existing)
            row = ReportORM(
                report_id=safe_rep,
                user_id=safe_user,
                document_id=safe_doc,
                comparison_id=safe_cmp,
                filename=record.filename,
                report_filename=record.report_filename,
                stored_path=record.stored_path,
                file_size_bytes=record.file_size_bytes,
                report_type=record.report_type,
                created_at=record.created_at,
            )
            session.add(row)
            session.flush()
            return self._to_record(row)

    def get_report(self, report_id: str, *, user_id: str) -> ReportRecord | None:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_rep = validate_identifier(report_id, field_name="report_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ReportORM).where(
                    ReportORM.report_id == safe_rep,
                    ReportORM.user_id == safe_user,
                )
            )
            return self._to_record(row) if row else None

    def list_reports(self, *, user_id: str) -> list[ReportRecord]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(ReportORM)
                .where(ReportORM.user_id == safe_user)
                .order_by(desc(ReportORM.created_at))
            ).all()
            return [self._to_record(r) for r in rows]

    def get_download_path(self, report_id: str, *, user_id: str) -> tuple[ReportRecord, Path]:
        record = self.get_report(report_id, user_id=user_id)
        if record is None:
            raise ReportNotFoundError(f"Report '{report_id}' was not found.")
        safe_user = validate_identifier(user_id, field_name="user_id")
        user_root = (self.reports_dir / safe_user).resolve()
        safe_path = validate_path_within(Path(record.stored_path), allowed_root=user_root)
        if not safe_path.exists() or not safe_path.is_file():
            raise ReportNotFoundError(f"Report file for '{report_id}' is unavailable.")
        return record, safe_path

    def delete_report(self, report_id: str, *, user_id: str) -> bool:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_rep = validate_identifier(report_id, field_name="report_id")
        with self.db.session_scope() as session:
            row = session.scalar(
                select(ReportORM).where(
                    ReportORM.report_id == safe_rep,
                    ReportORM.user_id == safe_user,
                )
            )
            if row is None:
                return False
            stored_path = row.stored_path
            session.delete(row)
            session.flush()
        self._remove_file_safely(stored_path)
        return True

    def delete_reports_for_document(self, document_id: str, *, user_id: str) -> int:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        paths_to_remove: list[str] = []
        with self.db.session_scope() as session:
            rows = session.scalars(
                select(ReportORM).where(
                    ReportORM.user_id == safe_user,
                    ReportORM.document_id == safe_doc,
                )
            ).all()
            for row in rows:
                paths_to_remove.append(row.stored_path)
                session.delete(row)
            session.flush()
        for path in paths_to_remove:
            self._remove_file_safely(path)
        return len(paths_to_remove)
