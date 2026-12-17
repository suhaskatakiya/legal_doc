"""Phase 15 independent tests for PDF analysis report generation and secure storage."""

from pathlib import Path

import pymupdf
import pytest

from app.generation.models import DEFAULT_LEGAL_DISCLAIMER, ModelMetadata
from app.legal_analysis import (
    ClauseComparisonItem,
    ClauseExtractionResult,
    ContractComparisonResult,
    ContractSourceEvidence,
    ExtractedClause,
    RiskAnalysisResult,
    RiskFinding,
)
from app.pipeline import DocumentRecord
from app.reports import (
    LocalReportStore,
    PDFReportGenerator,
    ReportNotFoundError,
)
from app.security import PathTraversalError


def _sample_inputs():
    doc = DocumentRecord(
        document_id="doc_rep_1",
        user_id="user_alice",
        filename="Service & Supply <Agreement>.pdf",
        stored_path="unused",
        file_type="pdf",
        file_size_bytes=4096,
        sha256="a" * 64,
        total_pages=2,
        has_reliable_pagination=True,
        total_chunks=4,
    )
    meta = ModelMetadata(
        provider="mock_gemini",
        model_name="gemini-3.5-flash-lite",
        temperature=0.1,
        max_output_tokens=1500,
    )
    clauses = ClauseExtractionResult(
        document_id="doc_rep_1",
        filename=doc.filename,
        clauses=[
            ExtractedClause(
                clause_id="doc_rep_1_clause_001",
                category="payment",
                title="Net 30 Payment & Fee Schedule",
                summary="Client pays $10,000 within 30 days <net>.",
                clause_text="Client shall pay $10,000 within 30 days.",
                source_id="S1",
                document_id="doc_rep_1",
                filename=doc.filename,
                chunk_id="doc_rep_1_chunk_0000",
                page_number=1,
                page_locator="Page 1",
                section_heading="1. PAYMENT",
                supporting_text="Client shall pay $10,000 within 30 days; secret AIzaSyDummySecretValue1234567890.",
            )
        ],
        categories_found=["payment"],
        categories_not_found=["indemnification", "non_compete"],
        model_info=meta,
    )
    risks = RiskAnalysisResult(
        document_id="doc_rep_1",
        filename=doc.filename,
        overall_screening_note="Preliminary screening recommends reviewing liability cap.",
        high_risk_count=1,
        medium_risk_count=0,
        low_risk_count=0,
        findings=[
            RiskFinding(
                finding_id="doc_rep_1_risk_001",
                severity="High",
                category="liability_concern",
                title="Unlimited liability exposure",
                explanation="No liability cap is stated in Clause 3.",
                supporting_text="Vendor assumes all direct and indirect damages.",
                source_id="S2",
                document_id="doc_rep_1",
                filename=doc.filename,
                chunk_id="doc_rep_1_chunk_0002",
                page_number=2,
                page_locator="Page 2",
                section_heading="3. LIABILITY",
                reason_for_human_review="Uncapped consequential damages carry high financial risk.",
                questions_for_lawyer=["Can we cap liability at 12 months of fees?"],
            )
        ],
        potentially_missing_clauses=["indemnification"],
        model_info=meta,
    )
    comparison = ContractComparisonResult(
        comparison_id="cmp_123",
        user_id="user_alice",
        document_a_id="doc_rep_1",
        document_a_filename="v1.pdf",
        document_b_id="doc_rep_2",
        document_b_filename="v2.pdf",
        summary="Payment terms changed from Net 30 to Net 60.",
        modified_count=1,
        differences=[
            ClauseComparisonItem(
                diff_id="diff_001",
                change_type="modified",
                focus_area="payment_terms",
                title="Net payment days changed",
                observed_difference="v1 states Net 30; v2 states Net 60.",
                ai_interpretation="Longer receivables cycle.",
                contract_a_text="Net 30",
                contract_b_text="Net 60",
                contract_a_evidence=ContractSourceEvidence(
                    source_id="A1",
                    document_id="doc_rep_1",
                    filename="v1.pdf",
                    chunk_id="c_a1",
                    page_number=1,
                    page_locator="Page 1",
                    supporting_text="Net 30",
                ),
                contract_b_evidence=ContractSourceEvidence(
                    source_id="B1",
                    document_id="doc_rep_2",
                    filename="v2.pdf",
                    chunk_id="c_b1",
                    page_number=1,
                    page_locator="Page 1",
                    supporting_text="Net 60",
                ),
            )
        ],
        model_info=meta,
    )
    return doc, clauses, risks, comparison


def test_pdf_report_generation_renders_all_sections_and_redacts_secrets() -> None:
    doc, clauses, risks, comparison = _sample_inputs()
    generator = PDFReportGenerator()
    pdf_bytes = generator.generate_document_report_bytes(
        document=doc,
        clause_extraction=clauses,
        risk_analysis=risks,
        comparison=comparison,
    )

    assert pdf_bytes.startswith(b"%PDF-")

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as parsed_pdf:
        full_text = "\n".join(page.get_text("text") for page in parsed_pdf)

    assert "AI Legal Document Analysis Report" in full_text
    assert "Service & Supply <Agreement>.pdf" in full_text
    assert "1. Document Summary" in full_text
    assert "2. Extracted Legal Clauses" in full_text
    assert "Net 30 Payment & Fee Schedule" in full_text
    assert "3. Legal Risk Screening Findings" in full_text
    assert "Unlimited liability exposure" in full_text
    assert "Can we cap liability at 12 months of fees?" in full_text
    assert "4. Potentially Missing or Unobserved Provisions" in full_text
    assert "Indemnification" in full_text
    normalized_text = " ".join(full_text.split())
    assert "5. Contract Comparison Summary" in normalized_text
    assert "Important Limitations & Legal Disclaimer" in normalized_text
    assert "does not constitute formal legal advice" in normalized_text
    # Secrets redacted even inside supporting excerpts
    assert "AIzaSyDummySecretValue" not in normalized_text
    assert "[REDACTED_SECRET]" in normalized_text


def test_report_store_isolation_download_and_path_traversal_guard(tmp_path: Path) -> None:
    doc, clauses, risks, _ = _sample_inputs()
    pdf_bytes = PDFReportGenerator().generate_document_report_bytes(
        document=doc,
        clause_extraction=clauses,
        risk_analysis=risks,
    )

    store = LocalReportStore(
        reports_dir=tmp_path / "reports",
        registry_path=tmp_path / "reports_reg.json",
    )
    rec = store.save_report_bytes(
        user_id="user_alice",
        report_id="rep_001",
        document_id="doc_rep_1",
        source_filename="contract.pdf",
        report_filename="analysis_rep_001.pdf",
        pdf_bytes=pdf_bytes,
    )

    loaded, path = store.get_download_path(rec.report_id, user_id="user_alice")
    assert loaded.report_id == "rep_001"
    assert path.exists()
    assert path.read_bytes().startswith(b"%PDF-")

    # Cross-user isolation
    assert store.list_reports(user_id="user_bob") == []
    with pytest.raises(ReportNotFoundError):
        store.get_download_path("rep_001", user_id="user_bob")
    assert store.delete_report("rep_001", user_id="user_bob") is False

    # Tampered stored_path outside reports_dir triggers PathTraversalError
    raw_data = store._read_all_unlocked()
    raw_data["user_alice::rep_001"]["stored_path"] = str(tmp_path.parent / "secret.txt")
    store._write_all_unlocked(raw_data)
    with pytest.raises(PathTraversalError):
        store.get_download_path("rep_001", user_id="user_alice")

    # Restore valid path and test delete_reports_for_document
    raw_data["user_alice::rep_001"]["stored_path"] = str(path)
    store._write_all_unlocked(raw_data)
    assert store.delete_reports_for_document("doc_rep_1", user_id="user_alice") == 1
    assert not path.exists()
