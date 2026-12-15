"""Tests for Phase 3 text preprocessing preserving legal structure and raw evidence."""

from pathlib import Path

import docx
import pymupdf

from app.config import PROJECT_ROOT
from app.ingestion import ingest_document
from app.preprocessing import (
    TextPreprocessor,
    extract_clause_number,
    is_heading_line,
    normalize_unicode,
    normalize_whitespace,
    preprocess_document,
    preprocess_documents,
)


def test_unicode_normalization_preserves_legal_characters() -> None:
    raw = (
        "Con\ufb01dentiality\u00a0Clause:\u200b \u201cEmployee\u201d agrees to pay $140,000 "
        "plus 1.5% interest under \u00a7 4.2 on January 15, 2026. Cafe\u0301\u00ad"
    )
    normalized = normalize_unicode(raw)

    assert "Confidentiality Clause:" in normalized
    assert '"Employee"' in normalized
    assert "$140,000" in normalized
    assert "1.5%" in normalized
    assert "\u00a7 4.2" in normalized
    assert "January 15, 2026" in normalized
    assert "Caf\u00e9" in normalized
    assert "\u200b" not in normalized
    assert "\u00ad" not in normalized


def test_whitespace_cleanup_and_empty_input() -> None:
    assert normalize_whitespace("") == ""
    assert normalize_unicode("") == ""
    assert TextPreprocessor().clean_text("   \n\t  ") == ""

    messy = "Clause   1.\t\tPayment\r\n\r\n\r\n\r\nClient   shall   pay   $5,000.  \n"
    cleaned = TextPreprocessor().clean_text(messy)
    assert cleaned == "Clause 1. Payment\n\nClient shall pay $5,000."


def test_paragraph_and_legal_clause_preservation(tmp_path: Path) -> None:
    txt_file = tmp_path / "clauses.txt"
    raw_content = (
        "1. PAYMENT TERMS\n"
        "Client shall pay $25,000 within 30 days\n"
        "of invoice receipt, with 1.5% late fee.\n\n"
        "1.1 Milestone Schedule\n"
        "(a) Initial deposit of 50% upon signing.\n"
        "(b) Final balance of 50% upon delivery."
    )
    txt_file.write_text(raw_content, encoding="utf-8")

    ingested = ingest_document(txt_file)
    preprocessed = preprocess_document(ingested)

    assert len(preprocessed.pages) == 1
    # TXT without form-feed has no invented page numbers in paragraphs
    assert preprocessed.pages[0].page_number is None
    assert preprocessed.pages[0].raw_text == ingested.pages[0].text

    paras = preprocessed.all_paragraphs
    texts = [p.cleaned_text for p in paras]
    assert "1. PAYMENT TERMS" in texts
    assert any("within 30 days of invoice receipt, with 1.5% late fee." in t for t in texts)
    assert any(t.startswith("(a) Initial deposit of 50%") for t in texts)
    assert any(t.startswith("(b) Final balance of 50%") for t in texts)

    # Headings and clause numbers are detected
    assert paras[0].is_heading is True
    assert paras[1].section_heading == "1. PAYMENT TERMS"
    assert extract_clause_number("(a) Initial deposit") == "(a)"
    assert is_heading_line("1. PAYMENT TERMS") is True
    assert is_heading_line("Client shall pay $25,000 within 30 days.") is False


def test_optional_header_footer_cleanup_keeps_legal_clauses(tmp_path: Path) -> None:
    pdf_path = tmp_path / "multi_page_headers.pdf"
    doc = pymupdf.open()
    for page_num in range(1, 5):
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            f"CONFIDENTIAL SERVICES AGREEMENT\n"
            f"{page_num}. CLAUSE TITLE\n"
            f"Party A shall indemnify Party B up to ${page_num * 10000} under Section {page_num}.1.\n"
            f"Page {page_num} of 4",
            fontsize=11,
        )
    doc.save(pdf_path)
    doc.close()

    ingested = ingest_document(pdf_path)

    # With header/footer stripping enabled
    stripped_doc = preprocess_document(ingested, strip_headers_footers=True)
    assert any("Page 1 of 4" in item for item in stripped_doc.removed_headers_footers)
    assert "CONFIDENTIAL SERVICES AGREEMENT" in stripped_doc.removed_headers_footers
    for idx, page in enumerate(stripped_doc.pages, start=1):
        assert page.page_number == idx
        assert f"Party A shall indemnify Party B up to ${idx * 10000}" in page.cleaned_text
        # Original raw text stays untouched for source evidence
        assert f"Page {idx} of 4" in page.raw_text

    # With header/footer stripping disabled
    unstripped_doc = preprocess_document(ingested, strip_headers_footers=False)
    assert unstripped_doc.removed_headers_footers == []
    assert "Page 1 of 4" in unstripped_doc.pages[0].cleaned_text


def test_preprocess_multiple_documents_preserves_metadata(tmp_path: Path) -> None:
    unpaginated_docx = tmp_path / "memo.docx"
    d = docx.Document()
    d.add_heading("LEGAL MEMORANDUM", level=1)
    d.add_paragraph("1. Background\nThe parties entered an agreement on March 1, 2026.")
    d.save(unpaginated_docx)

    pdf_doc = ingest_document(PROJECT_ROOT / "sample_documents" / "employment.pdf")
    docx_doc = ingest_document(unpaginated_docx)

    results = preprocess_documents([pdf_doc, docx_doc])
    assert len(results) == 2

    # PDF keeps exact page numbers
    assert results[0].metadata.filename == "employment.pdf"
    assert [p.page_number for p in results[0].pages] == [1, 2]

    # Unpaginated DOCX does not invent page numbers
    assert results[1].metadata.has_reliable_pagination is False
    assert results[1].pages[0].page_number is None
