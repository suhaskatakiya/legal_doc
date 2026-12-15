"""Tests for Phase 4 legal-aware chunking, metadata, overlap, and edge cases."""

from pathlib import Path

import docx
import pymupdf
import pytest

from app.chunking import LegalChunker, chunk_document, chunk_documents
from app.config import PROJECT_ROOT
from app.ingestion import ingest_document
from app.preprocessing import preprocess_document, preprocess_documents


def test_chunk_size_and_overlap_configuration() -> None:
    default_chunker = LegalChunker()
    assert default_chunker.chunk_size == 1000
    assert default_chunker.chunk_overlap == 200

    with pytest.raises(ValueError):
        LegalChunker(chunk_size=0)
    with pytest.raises(ValueError):
        LegalChunker(chunk_size=500, chunk_overlap=-1)
    with pytest.raises(ValueError):
        LegalChunker(chunk_size=500, chunk_overlap=500)


def test_chunking_preserves_legal_clauses_and_pdf_metadata() -> None:
    ingested = ingest_document(PROJECT_ROOT / "sample_documents" / "employment.pdf")
    preprocessed = preprocess_document(ingested)

    chunks = chunk_document(preprocessed, document_id="emp_001", chunk_size=550, chunk_overlap=100)
    assert len(chunks) >= 2

    for expected_idx, chunk in enumerate(chunks):
        assert len(chunk.text) <= 550
        assert chunk.metadata.document_id == "emp_001"
        assert chunk.metadata.filename == "employment.pdf"
        assert chunk.metadata.chunk_index == expected_idx
        assert chunk.metadata.chunk_id == f"emp_001_chunk_{expected_idx:04d}"
        assert chunk.metadata.page_number in (1, 2)
        assert "Page" in chunk.metadata.page_locator
        assert chunk.raw_text

    # Section headings and clause numbers are captured
    headings = [c.metadata.section_heading for c in chunks if c.metadata.section_heading]
    assert any("EMPLOYMENT AGREEMENT" in h or "POSITION" in h or "TERMINATION" in h for h in headings)


def test_chunk_overlap_shares_trailing_context() -> None:
    long_clause = (
        "1. INDEMNIFICATION. "
        + " ".join(f"Sentence number {i} specifies mutual indemnification obligations." for i in range(1, 25))
    )
    chunker = LegalChunker(chunk_size=300, chunk_overlap=80)
    chunks = chunker.chunk_text(long_clause, filename="indemnity.txt", document_id="doc_ovl")

    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk.text) <= 300

    # Verify consecutive chunks share overlapping words from the end of the previous chunk
    words_0_tail = set(chunks[0].text.split()[-6:])
    words_1_head = set(chunks[1].text.split()[:15])
    assert len(words_0_tail.intersection(words_1_head)) >= 2

    # With overlap=0, no overlap words are intentionally carried
    no_ovl_chunks = LegalChunker(chunk_size=300, chunk_overlap=0).chunk_text(long_clause)
    assert len(no_ovl_chunks) >= 2


def test_exceptionally_long_clause_with_subclauses_and_unbroken_token() -> None:
    subclause_text = (
        "2. OBLIGATIONS. "
        "(a) Provider shall maintain SOC2 Type II compliance and encryption at rest across all storage clusters. "
        "(b) Provider shall notify Client within twenty-four (24) hours of any confirmed security incident affecting Client Data. "
        "(c) Provider shall cooperate fully with forensic investigations and regulatory notifications under applicable law. "
        + "X" * 450
    )
    chunker = LegalChunker(chunk_size=220, chunk_overlap=40)
    chunks = chunker.chunk_text(subclause_text, document_id="long_doc")

    assert len(chunks) >= 4
    for chunk in chunks:
        assert len(chunk.text) <= 220
        assert chunk.text.strip() != ""


def test_docx_unpaginated_vs_explicit_page_breaks(tmp_path: Path) -> None:
    # 1. Unpaginated DOCX: must NOT invent page numbers
    unpaginated_path = tmp_path / "unpaginated.docx"
    d = docx.Document()
    d.add_heading("1. Confidentiality", level=1)
    d.add_paragraph("All non-public technical specifications remain strictly confidential.")
    d.add_heading("2. Term", level=1)
    d.add_paragraph("This agreement remains effective for three (3) years from execution.")
    d.save(unpaginated_path)

    pre_unpaginated = preprocess_document(ingest_document(unpaginated_path))
    chunks_unpaginated = chunk_document(pre_unpaginated, document_id="docx_unpag")
    assert len(chunks_unpaginated) >= 1
    for chunk in chunks_unpaginated:
        assert chunk.metadata.page_number is None
        assert chunk.metadata.page_numbers == []
        assert "Paragraph" in chunk.metadata.page_locator
        assert "Page " not in chunk.metadata.page_locator

    # 2. Explicit page-break DOCX (sample nda.docx): preserves explicit page break locators
    pre_paginated = preprocess_document(ingest_document(PROJECT_ROOT / "sample_documents" / "nda.docx"))
    chunks_paginated = chunk_document(pre_paginated, document_id="docx_pag", chunk_size=300, chunk_overlap=50)
    assert any(c.metadata.page_number == 1 for c in chunks_paginated)
    assert any(c.metadata.page_number == 2 for c in chunks_paginated)
    assert any("Page Break" in c.metadata.page_locator for c in chunks_paginated)


def test_chunk_multiple_documents() -> None:
    sample_dir = PROJECT_ROOT / "sample_documents"
    ingested_list = [
        ingest_document(sample_dir / "employment.pdf"),
        ingest_document(sample_dir / "nda.docx"),
        ingest_document(sample_dir / "service_agreement.txt"),
    ]
    preprocessed_list = preprocess_documents(ingested_list)

    result = chunk_documents(
        preprocessed_list,
        document_ids={
            "employment.pdf": "doc_emp",
            "nda.docx": "doc_nda",
            "service_agreement.txt": "doc_msa",
        },
        chunk_size=600,
        chunk_overlap=100,
    )

    assert result.total_chunks == len(result.chunks)
    assert set(result.document_chunk_counts.keys()) == {"doc_emp", "doc_nda", "doc_msa"}
    assert all(count >= 1 for count in result.document_chunk_counts.values())

    # Verify payload helper produces serializable dictionary for future vector/BM25 steps
    payload = result.chunks[0].to_payload()
    assert "text" in payload
    assert "document_id" in payload
    assert "page_locator" in payload


def test_empty_input_and_scanned_pdf_edge_cases(tmp_path: Path) -> None:
    chunker = LegalChunker()
    assert chunker.chunk_text("") == []
    assert chunker.chunk_text("   \n\n\t  ") == []

    # Scanned PDF with 0 extracted text should produce 0 chunks cleanly without crashing
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 80), False)
    pix.clear_with(255)
    scanned_pdf = tmp_path / "scanned.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(20, 20, 100, 100), pixmap=pix)
    doc.save(scanned_pdf)
    doc.close()

    pre_scanned = preprocess_document(ingest_document(scanned_pdf))
    assert chunker.chunk_document(pre_scanned) == []
