"""Phase 16 unit and integration tests for SQLAlchemy models, Alembic, SQL stores, and JSON migration."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable

from app.database import (
    AnalysisResultORM,
    Base,
    ContractComparisonORM,
    ConversationORM,
    DatabaseManager,
    DocumentORM,
    DuplicateUserEmailError,
    ExtractedClauseORM,
    MessageORM,
    ProcessingJobORM,
    ReportORM,
    RiskFindingORM,
    SQLAnalysisStore,
    SQLComparisonStore,
    SQLConversationStore,
    SQLDocumentStore,
    SQLProcessingJobStore,
    SQLReportStore,
    SQLUserStore,
    migrate_json_registries_to_sql,
)
from app.generation.models import (
    Citation,
    GeneratedAnswerResponse,
    ModelMetadata,
    SupportingEvidenceItem,
)
from app.legal_analysis import (
    ClauseComparisonItem,
    ClauseExtractionResult,
    ContractComparisonResult,
    ContractSourceEvidence,
    ExtractedClause,
    LocalAnalysisStore,
    LocalComparisonStore,
    RiskAnalysisResult,
    RiskFinding,
)
from app.pipeline import LocalConversationStore, LocalDocumentStore
from app.pipeline.models import DocumentRecord
from app.reports import LocalReportStore, ReportNotFoundError
from app.security.guards import SecurityValidationError


def _make_model_meta() -> ModelMetadata:
    return ModelMetadata(
        provider="mock_gemini",
        model_name="gemini-3.5-flash-lite",
        temperature=0.1,
        max_output_tokens=1500,
    )


def _make_doc_record(user_id: str, doc_id: str, filename: str, upload_dir: Path) -> DocumentRecord:
    user_dir = upload_dir / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    p = user_dir / f"{doc_id}_{filename}"
    p.write_text("Contract sample content.", encoding="utf-8")
    now = datetime.now(timezone.utc)
    return DocumentRecord(
        document_id=doc_id,
        user_id=user_id,
        filename=filename,
        stored_path=str(p),
        file_type="txt",
        file_size_bytes=24,
        sha256="a" * 64,
        total_pages=1,
        has_reliable_pagination=False,
        total_chunks=1,
        status="indexed",
        created_at=now,
        updated_at=now,
    )


def test_alembic_upgrade_downgrade_and_postgresql_ddl_compilation(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parent.parent
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(cfg, "head")

    db = DatabaseManager(database_url=f"sqlite:///{db_file.as_posix()}")
    try:
        tables = set(inspect(db.engine).get_table_names())
        expected_10 = {
            "users",
            "documents",
            "processing_jobs",
            "conversations",
            "messages",
            "analysis_results",
            "extracted_clauses",
            "risk_findings",
            "contract_comparisons",
            "reports",
        }
        assert expected_10.issubset(tables)
    finally:
        db.dispose()

    command.downgrade(cfg, "base")
    db_after_down = DatabaseManager(database_url=f"sqlite:///{db_file.as_posix()}")
    try:
        remaining = set(inspect(db_after_down.engine).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        db_after_down.dispose()

    command.upgrade(cfg, "head")

    # Verify PostgreSQL dialect DDL generation cleanly compiles JSONB + composite FKs
    pg_dialect = postgresql.dialect()
    pg_ddl = "\n".join(
        str(CreateTable(tbl).compile(dialect=pg_dialect)) for tbl in Base.metadata.sorted_tables
    )
    assert "JSONB" in pg_ddl
    assert "fk_analysis_results_user_document" in pg_ddl
    assert "fk_reports_user_document" in pg_ddl


def test_cross_user_foreign_keys_constraints_and_cascades(tmp_path: Path) -> None:
    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'fk_test.db').as_posix()}",
        auto_create_tables=True,
    )
    try:
        users = SQLUserStore(db)
        alice = users.create_user(email="alice@example.com", password_hash="hash_a", user_id="usr_alice")
        bob = users.create_user(email="bob@example.com", password_hash="hash_b", user_id="usr_bob")

        with pytest.raises(DuplicateUserEmailError):
            users.create_user(email="ALICE@example.com", password_hash="hash_dup")

        docs = SQLDocumentStore(db, upload_dir=tmp_path / "uploads")
        # Identical document_id allowed cleanly for two separate users without PK clash
        rec_a = _make_doc_record(alice.user_id, "sharedhash123456", "contract.txt", tmp_path / "uploads")
        rec_b = _make_doc_record(bob.user_id, "sharedhash123456", "contract.txt", tmp_path / "uploads")
        docs.save_record(rec_a)
        docs.save_record(rec_b)

        # Cross-user FK violation: Bob cannot attach an AnalysisResult or Report to Alice's unique doc_id
        only_alice_doc = _make_doc_record(alice.user_id, "alice_only_doc01", "secret.txt", tmp_path / "uploads")
        docs.save_record(only_alice_doc)

        with pytest.raises(IntegrityError):
            with db.session_scope() as session:
                session.add(
                    AnalysisResultORM(
                        analysis_id="anl_forged",
                        user_id=bob.user_id,
                        document_id=only_alice_doc.document_id,
                        version=1,
                        is_latest=True,
                        filename="secret.txt",
                    )
                )

        with pytest.raises(IntegrityError):
            with db.session_scope() as session:
                session.add(
                    ReportORM(
                        report_id="rep_forged",
                        user_id=bob.user_id,
                        document_id=only_alice_doc.document_id,
                        filename="secret.txt",
                        report_filename="secret.pdf",
                        stored_path=str(tmp_path / "reports" / "bad.pdf"),
                        file_size_bytes=10,
                        report_type="document_analysis",
                    )
                )

        # Test cascades on Alice's data
        jobs = SQLProcessingJobStore(db)
        job = jobs.create_job(user_id=alice.user_id, filename="secret.txt")
        jobs.update_job(
            job.job_id,
            user_id=alice.user_id,
            status="completed",
            stage="completed",
            progress_percent=100,
            document_id=only_alice_doc.document_id,
        )

        convs = SQLConversationStore(db)
        conv = convs.create_conversation(user_id=alice.user_id, document_ids=[only_alice_doc.document_id])
        convs.append_turn(
            conv.conversation_id,
            user_id=alice.user_id,
            user_question="What is the salary?",
            response=GeneratedAnswerResponse(
                answer="Salary is $100k [S1].",
                citations=[],
                supporting_evidence=[],
                model_info=_make_model_meta(),
            ),
        )
        # Cross-user message insert blocked by composite FK
        with pytest.raises(IntegrityError):
            with db.session_scope() as session:
                session.add(
                    MessageORM(
                        message_id="msg_forged",
                        conversation_id=conv.conversation_id,
                        user_id=bob.user_id,
                        sequence_index=99,
                        role="user",
                        content="Intrusion",
                    )
                )

        # Delete document -> cascades to reports/analyses and nulls job.document_id
        assert docs.delete_record(only_alice_doc.document_id, user_id=alice.user_id) is not None
        updated_job = jobs.get_job(job.job_id, user_id=alice.user_id)
        assert updated_job is not None
        assert updated_job.document_id is None

        # Delete conversation -> cascades to messages
        assert convs.delete_conversation(conv.conversation_id, user_id=alice.user_id) is True
        with db.session_scope() as session:
            assert session.query(MessageORM).filter_by(conversation_id=conv.conversation_id).count() == 0
    finally:
        db.dispose()


def test_sql_repositories_historical_analysis_and_report_traversal_guard(tmp_path: Path) -> None:
    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'stores_test.db').as_posix()}",
        auto_create_tables=True,
    )
    try:
        users = SQLUserStore(db)
        alice = users.create_user(email="alice2@example.com", password_hash="h", user_id="usr_alice2")
        bob = users.create_user(email="bob2@example.com", password_hash="h", user_id="usr_bob2")

        docs = SQLDocumentStore(db, upload_dir=tmp_path / "uploads")
        doc_a = _make_doc_record(alice.user_id, "doc_aaaa11112222", "v1.txt", tmp_path / "uploads")
        doc_b = _make_doc_record(alice.user_id, "doc_bbbb11112222", "v2.txt", tmp_path / "uploads")
        docs.save_record(doc_a)
        docs.save_record(doc_b)

        analysis = SQLAnalysisStore(db)
        meta = _make_model_meta()
        clause_v1 = ClauseExtractionResult(
            document_id=doc_a.document_id,
            filename="v1.txt",
            clauses=[
                ExtractedClause(
                    clause_id="clause_1",
                    category="payment",
                    title="Salary v1",
                    summary="Pays $100k.",
                    clause_text="Annual salary is $100,000.",
                    source_id="S1",
                    document_id=doc_a.document_id,
                    filename="v1.txt",
                    chunk_id="c1",
                    page_number=None,
                    page_locator="Paragraph 1",
                    supporting_text="Annual salary is $100,000.",
                )
            ],
            categories_found=["payment"],
            categories_not_found=["termination"],
            model_info=meta,
        )
        risk_v1 = RiskAnalysisResult(
            document_id=doc_a.document_id,
            filename="v1.txt",
            overall_screening_note="Note v1",
            low_risk_count=1,
            findings=[
                RiskFinding(
                    finding_id="finding_1",
                    severity="Low",
                    category="unclear_payment_terms",
                    title="Check payment schedule",
                    explanation="Schedule omitted.",
                    supporting_text="Annual salary is $100,000.",
                    source_id="S1",
                    document_id=doc_a.document_id,
                    filename="v1.txt",
                    chunk_id="c1",
                    page_locator="Paragraph 1",
                    reason_for_human_review="Confirm pay dates.",
                    questions_for_lawyer=["Biweekly or monthly?"],
                )
            ],
            model_info=meta,
        )
        analysis.save_clause_extraction(
            user_id=alice.user_id, document_id=doc_a.document_id, filename="v1.txt", result=clause_v1
        )
        analysis.save_risk_analysis(
            user_id=alice.user_id, document_id=doc_a.document_id, filename="v1.txt", result=risk_v1
        )

        # Save identical clause_id="clause_1" on doc_b (verifies non-colliding normalized PKs)
        clause_doc_b = clause_v1.model_copy(update={"document_id": doc_b.document_id, "filename": "v2.txt"})
        clause_doc_b.clauses[0] = clause_doc_b.clauses[0].model_copy(update={"document_id": doc_b.document_id})
        analysis.save_clause_extraction(
            user_id=alice.user_id, document_id=doc_b.document_id, filename="v2.txt", result=clause_doc_b
        )

        # Refresh doc_a -> preserves version 1 in history while marking version 2 as latest
        clause_v2 = clause_v1.model_copy()
        clause_v2.clauses[0] = clause_v1.clauses[0].model_copy(update={"title": "Salary v2"})
        analysis.save_clause_extraction(
            user_id=alice.user_id,
            document_id=doc_a.document_id,
            filename="v1.txt",
            result=clause_v2,
            create_new_version=True,
        )
        analysis.save_risk_analysis(
            user_id=alice.user_id,
            document_id=doc_a.document_id,
            filename="v1.txt",
            result=risk_v1.model_copy(update={"overall_screening_note": "Note v2"}),
            create_new_version=True,
        )

        history = analysis.list_bundle_history(doc_a.document_id, user_id=alice.user_id)
        assert len(history) == 2
        assert history[0].clause_extraction is not None
        assert history[0].clause_extraction.clauses[0].title == "Salary v2"
        assert history[0].risk_analysis is not None
        assert history[0].risk_analysis.overall_screening_note == "Note v2"
        assert history[1].clause_extraction is not None
        assert history[1].clause_extraction.clauses[0].title == "Salary v1"
        assert history[1].risk_analysis is not None
        assert history[1].risk_analysis.overall_screening_note == "Note v1"

        # Comparison + Report + ON DELETE SET NULL for comparison
        cmps = SQLComparisonStore(db)
        cmp_res = ContractComparisonResult(
            comparison_id="cmp_112233445566",
            user_id=alice.user_id,
            document_a_id=doc_a.document_id,
            document_a_filename="v1.txt",
            document_b_id=doc_b.document_id,
            document_b_filename="v2.txt",
            summary="Modified salary",
            modified_count=1,
            differences=[
                ClauseComparisonItem(
                    diff_id="diff_1",
                    change_type="modified",
                    focus_area="payment_terms",
                    title="Salary updated",
                    observed_difference="Different amount",
                    ai_interpretation="Raise",
                    contract_a_evidence=ContractSourceEvidence(
                        source_id="A1",
                        document_id=doc_a.document_id,
                        filename="v1.txt",
                        chunk_id="c1",
                        page_locator="Paragraph 1",
                        supporting_text="$100k",
                    ),
                )
            ],
            model_info=meta,
        )
        cmps.save_comparison(cmp_res)

        reports = SQLReportStore(db, reports_dir=tmp_path / "reports")
        rep = reports.save_report_bytes(
            user_id=alice.user_id,
            report_id="rep_112233445566",
            document_id=doc_a.document_id,
            source_filename="v1.txt",
            report_filename="report.pdf",
            pdf_bytes=b"%PDF-1.4 sample",
            report_type="comparison",
            comparison_id=cmp_res.comparison_id,
        )
        assert reports.get_report(rep.report_id, user_id=bob.user_id) is None
        with pytest.raises(ReportNotFoundError):
            reports.get_download_path(rep.report_id, user_id=bob.user_id)

        # Path traversal tamper check
        with db.session_scope() as session:
            row = session.get(ReportORM, rep.report_id)
            assert row is not None
            row.stored_path = str(tmp_path / "outside.pdf")
        with pytest.raises(SecurityValidationError):
            reports.get_download_path(rep.report_id, user_id=alice.user_id)

        # Deleting comparison keeps report and sets comparison_id = NULL
        assert cmps.delete_comparison(cmp_res.comparison_id, user_id=alice.user_id) is True
        after_cmp_del = reports.get_report(rep.report_id, user_id=alice.user_id)
        assert after_cmp_del is not None
        assert after_cmp_del.comparison_id is None
    finally:
        db.dispose()


def test_idempotent_json_to_sql_migration_preserves_originals_and_files(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    uploads_dir = data_dir / "uploads"
    reports_dir = data_dir / "reports"

    local_docs = LocalDocumentStore(upload_dir=uploads_dir, registry_path=data_dir / "documents_registry.json")
    local_convs = LocalConversationStore(registry_path=data_dir / "conversations_registry.json")
    local_analysis = LocalAnalysisStore(registry_path=data_dir / "analysis_registry.json")
    local_cmp = LocalComparisonStore(registry_path=data_dir / "comparisons_registry.json")
    local_rep = LocalReportStore(reports_dir=reports_dir, registry_path=data_dir / "reports_registry.json")

    uid = "local_dev_user"
    doc1 = _make_doc_record(uid, "doc_mig111111111", "a.txt", uploads_dir)
    doc2 = _make_doc_record(uid, "doc_mig222222222", "b.txt", uploads_dir)
    local_docs.save_record(doc1)
    local_docs.save_record(doc2)

    conv = local_convs.create_conversation(user_id=uid, title="Chat 1", document_ids=[doc1.document_id])
    local_convs.append_turn(
        conv.conversation_id,
        user_id=uid,
        user_question="Summary?",
        response=GeneratedAnswerResponse(
            answer="Summary [S1].",
            citations=[
                Citation(
                    source_id="S1",
                    document_id=doc1.document_id,
                    filename="a.txt",
                    chunk_id="c1",
                    page_locator="Paragraph 1",
                    supporting_text="Contract sample content.",
                )
            ],
            supporting_evidence=[
                SupportingEvidenceItem(
                    source_id="S1",
                    document_id=doc1.document_id,
                    filename="a.txt",
                    chunk_id="c1",
                    page_locator="Paragraph 1",
                    excerpt="Contract sample content.",
                )
            ],
            model_info=_make_model_meta(),
        ),
    )

    meta = _make_model_meta()
    local_analysis.save_clause_extraction(
        user_id=uid,
        document_id=doc1.document_id,
        filename="a.txt",
        result=ClauseExtractionResult(
            document_id=doc1.document_id,
            filename="a.txt",
            clauses=[],
            categories_found=[],
            categories_not_found=["termination"],
            model_info=meta,
        ),
    )
    local_cmp.save_comparison(
        ContractComparisonResult(
            comparison_id="cmp_mig111111111",
            user_id=uid,
            document_a_id=doc1.document_id,
            document_a_filename="a.txt",
            document_b_id=doc2.document_id,
            document_b_filename="b.txt",
            summary="Diff",
            model_info=meta,
        )
    )
    rep = local_rep.save_report_bytes(
        user_id=uid,
        report_id="rep_mig111111111",
        document_id=doc1.document_id,
        source_filename="a.txt",
        report_filename="a_report.pdf",
        pdf_bytes=b"%PDF-1.4 migrated",
    )

    original_docs_bytes = (data_dir / "documents_registry.json").read_bytes()

    db = DatabaseManager(
        database_url=f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}",
        auto_create_tables=True,
    )
    try:
        first = migrate_json_registries_to_sql(
            db, data_dir=data_dir, upload_dir=uploads_dir, reports_dir=reports_dir
        )
        assert first.verified is True
        assert first.users_ensured == 1
        assert first.documents_migrated == 2
        assert first.conversations_migrated == 1
        assert first.messages_migrated == 2
        assert first.analyses_migrated == 1
        assert first.comparisons_migrated == 1
        assert first.reports_migrated == 1

        # Second run must be strictly idempotent with 0 duplicates and untouched source files
        second = migrate_json_registries_to_sql(
            db, data_dir=data_dir, upload_dir=uploads_dir, reports_dir=reports_dir
        )
        assert second.verified is True
        assert second.documents_migrated == 0
        assert second.documents_skipped == 2
        assert second.conversations_migrated == 0
        assert second.conversations_skipped == 1
        assert second.analyses_migrated == 0
        assert second.analyses_skipped == 1
        assert second.comparisons_migrated == 0
        assert second.comparisons_skipped == 1
        assert second.reports_migrated == 0
        assert second.reports_skipped == 1

        # Originals & physical files preserved on disk
        assert (data_dir / "documents_registry.json").read_bytes() == original_docs_bytes
        assert Path(doc1.stored_path).exists()
        assert Path(rep.stored_path).exists()
    finally:
        db.dispose()
