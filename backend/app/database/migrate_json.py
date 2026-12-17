"""Idempotent JSON-to-SQL migration utility (Phase 16).

Reads existing JSON registries in read-only mode (never deletes or modifies source
JSON files or disk uploads/reports), inserts missing records into PostgreSQL/SQLite,
and verifies migrated records against the database.
"""

import json
import logging
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.config import settings
from app.database.orm_models import (
    AnalysisResultORM,
    ContractComparisonORM,
    ConversationORM,
    DocumentORM,
    MessageORM,
    ReportORM,
)
from app.database.session import DatabaseManager
from app.database.stores import (
    SQLAnalysisStore,
    SQLComparisonStore,
    SQLDocumentStore,
    SQLReportStore,
)
from app.database.user_store import SQLUserStore
from app.legal_analysis.models import ContractComparisonResult, DocumentAnalysisBundle
from app.pipeline.conversation_store import ConversationRecord
from app.pipeline.models import DocumentRecord
from app.reports.models import ReportRecord
from app.security.guards import SecretMaskingFilter, validate_identifier

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())


class JsonMigrationSummary(BaseModel):
    """Structured summary and verification status of a JSON-to-SQL migration."""

    users_ensured: int = 0
    documents_migrated: int = 0
    documents_skipped: int = 0
    conversations_migrated: int = 0
    conversations_skipped: int = 0
    messages_migrated: int = 0
    analyses_migrated: int = 0
    analyses_skipped: int = 0
    comparisons_migrated: int = 0
    comparisons_skipped: int = 0
    reports_migrated: int = 0
    reports_skipped: int = 0
    verified: bool = False
    errors: list[str] = Field(default_factory=list)


def _read_registry_dict(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object in registry '{path.name}'.")
    return parsed


def migrate_json_registries_to_sql(
    db: DatabaseManager,
    *,
    data_dir: Path | None = None,
    upload_dir: Path | None = None,
    reports_dir: Path | None = None,
) -> JsonMigrationSummary:
    """
    Idempotently migrate Phase 10-15 JSON registries into SQL tables without modifying
    original JSON files, uploaded documents, or generated PDF report files.
    """
    resolved_data = (
        settings.resolve_path(Path(data_dir))
        if data_dir is not None
        else settings.resolve_path(settings.DATA_DIR)
    )
    resolved_uploads = (
        settings.resolve_path(Path(upload_dir))
        if upload_dir is not None
        else settings.resolve_path(settings.UPLOAD_DIR)
    )
    resolved_reports = (
        settings.resolve_path(Path(reports_dir))
        if reports_dir is not None
        else settings.resolve_path(settings.REPORTS_DIR)
    )

    user_store = SQLUserStore(db)
    doc_store = SQLDocumentStore(db, upload_dir=resolved_uploads)
    analysis_store = SQLAnalysisStore(db)
    cmp_store = SQLComparisonStore(db)
    report_store = SQLReportStore(db, reports_dir=resolved_reports)

    summary = JsonMigrationSummary()
    ensured_users: set[str] = set()

    def _ensure_user(uid: str) -> str:
        safe_uid = validate_identifier(uid, field_name="user_id")
        if safe_uid not in ensured_users:
            existed = user_store.get_by_user_id(safe_uid) is not None
            user_store.ensure_user_exists(user_id=safe_uid)
            if not existed:
                summary.users_ensured += 1
            ensured_users.add(safe_uid)
        return safe_uid

    # 1. Documents (must precede analyses, comparisons, and reports for FK integrity)
    docs_json = _read_registry_dict(resolved_data / "documents_registry.json")
    expected_doc_keys: set[tuple[str, str]] = set()
    for val in docs_json.values():
        rec = DocumentRecord.model_validate(val)
        safe_uid = _ensure_user(rec.user_id)
        expected_doc_keys.add((safe_uid, rec.document_id))
        if doc_store.get_record(rec.document_id, user_id=safe_uid) is not None:
            summary.documents_skipped += 1
            continue
        doc_store.save_record(rec)
        summary.documents_migrated += 1

    # 2. Conversations & ordered Messages
    convs_json = _read_registry_dict(resolved_data / "conversations_registry.json")
    expected_conv_keys: set[tuple[str, str]] = set()
    for val in convs_json.values():
        conv = ConversationRecord.model_validate(val)
        safe_uid = _ensure_user(conv.user_id)
        expected_conv_keys.add((safe_uid, conv.conversation_id))
        with db.session_scope() as session:
            existing_conv = session.get(ConversationORM, conv.conversation_id)
            if existing_conv is not None:
                summary.conversations_skipped += 1
                continue
            session.add(
                ConversationORM(
                    conversation_id=conv.conversation_id,
                    user_id=safe_uid,
                    title=conv.title[:120],
                    document_ids=list(conv.document_ids),
                    created_at=conv.created_at,
                    updated_at=conv.updated_at,
                )
            )
            session.flush()
            for idx, msg in enumerate(conv.messages):
                session.add(
                    MessageORM(
                        message_id=msg.message_id,
                        conversation_id=conv.conversation_id,
                        user_id=safe_uid,
                        sequence_index=idx,
                        role=msg.role,
                        content=msg.content,
                        citations=[c.model_dump(mode="json") for c in msg.citations],
                        supporting_evidence=[
                            e.model_dump(mode="json") for e in msg.supporting_evidence
                        ],
                        insufficient_evidence=msg.insufficient_evidence,
                        warnings=list(msg.warnings),
                        created_at=msg.created_at,
                    )
                )
                summary.messages_migrated += 1
            summary.conversations_migrated += 1

    # 3. Document Analysis Bundles (Clauses + Risk Findings)
    analysis_json = _read_registry_dict(resolved_data / "analysis_registry.json")
    expected_analysis_keys: set[tuple[str, str]] = set()
    for val in analysis_json.values():
        bundle = DocumentAnalysisBundle.model_validate(val)
        safe_uid = _ensure_user(bundle.user_id)
        if doc_store.get_record(bundle.document_id, user_id=safe_uid) is None:
            summary.errors.append(
                f"Skipped analysis for missing document '{bundle.document_id}' (user '{safe_uid}')."
            )
            continue
        expected_analysis_keys.add((safe_uid, bundle.document_id))
        if analysis_store.get_bundle(bundle.document_id, user_id=safe_uid) is not None:
            summary.analyses_skipped += 1
            continue
        if bundle.clause_extraction is not None:
            analysis_store.save_clause_extraction(
                user_id=safe_uid,
                document_id=bundle.document_id,
                filename=bundle.filename,
                result=bundle.clause_extraction,
            )
        if bundle.risk_analysis is not None:
            analysis_store.save_risk_analysis(
                user_id=safe_uid,
                document_id=bundle.document_id,
                filename=bundle.filename,
                result=bundle.risk_analysis,
            )
        summary.analyses_migrated += 1

    # 4. Contract Comparisons
    cmp_json = _read_registry_dict(resolved_data / "comparisons_registry.json")
    expected_cmp_keys: set[tuple[str, str]] = set()
    for val in cmp_json.values():
        cmp_res = ContractComparisonResult.model_validate(val)
        safe_uid = _ensure_user(cmp_res.user_id)
        if (
            doc_store.get_record(cmp_res.document_a_id, user_id=safe_uid) is None
            or doc_store.get_record(cmp_res.document_b_id, user_id=safe_uid) is None
        ):
            summary.errors.append(
                f"Skipped comparison '{cmp_res.comparison_id}' because referenced documents are missing."
            )
            continue
        expected_cmp_keys.add((safe_uid, cmp_res.comparison_id))
        if cmp_store.get_comparison(cmp_res.comparison_id, user_id=safe_uid) is not None:
            summary.comparisons_skipped += 1
            continue
        cmp_store.save_comparison(cmp_res)
        summary.comparisons_migrated += 1

    # 5. Generated Reports
    rep_json = _read_registry_dict(resolved_data / "reports_registry.json")
    expected_report_keys: set[tuple[str, str]] = set()
    for val in rep_json.values():
        rep = ReportRecord.model_validate(val)
        safe_uid = _ensure_user(rep.user_id)
        if doc_store.get_record(rep.document_id, user_id=safe_uid) is None:
            summary.errors.append(
                f"Skipped report '{rep.report_id}' because document '{rep.document_id}' is missing."
            )
            continue
        if rep.comparison_id and cmp_store.get_comparison(rep.comparison_id, user_id=safe_uid) is None:
            rep = rep.model_copy(update={"comparison_id": None})
        expected_report_keys.add((safe_uid, rep.report_id))
        if report_store.get_report(rep.report_id, user_id=safe_uid) is not None:
            summary.reports_skipped += 1
            continue
        report_store.save_existing_report_record(rep)
        summary.reports_migrated += 1

    # 6. Verification pass against SQL tables
    with db.session_scope() as session:
        docs_ok = all(
            session.get(DocumentORM, (u, d)) is not None for u, d in expected_doc_keys
        )
        convs_ok = all(
            session.scalar(
                select(ConversationORM).where(
                    ConversationORM.user_id == u, ConversationORM.conversation_id == c
                )
            )
            is not None
            for u, c in expected_conv_keys
        )
        analyses_ok = all(
            session.scalar(
                select(AnalysisResultORM).where(
                    AnalysisResultORM.user_id == u, AnalysisResultORM.document_id == d
                )
            )
            is not None
            for u, d in expected_analysis_keys
        )
        cmps_ok = all(
            session.scalar(
                select(ContractComparisonORM).where(
                    ContractComparisonORM.user_id == u,
                    ContractComparisonORM.comparison_id == cid,
                )
            )
            is not None
            for u, cid in expected_cmp_keys
        )
        reps_ok = all(
            session.scalar(
                select(ReportORM).where(ReportORM.user_id == u, ReportORM.report_id == rid)
            )
            is not None
            for u, rid in expected_report_keys
        )
    summary.verified = (
        not summary.errors and docs_ok and convs_ok and analyses_ok and cmps_ok and reps_ok
    )
    return summary


if __name__ == "__main__":
    manager = DatabaseManager(auto_create_tables=True)
    try:
        result = migrate_json_registries_to_sql(manager)
        print(result.model_dump_json(indent=2))
    finally:
        manager.dispose()
