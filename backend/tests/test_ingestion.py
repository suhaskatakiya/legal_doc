"""Comprehensive Phase 2 tests for PDF, DOCX, and TXT ingestion, validation, and OCR hooks."""

from pathlib import Path

import docx
import pymupdf
import pytest

from app.config import PROJECT_ROOT
from app.ingestion import (
    CorruptedDocumentError,
    DocumentIngestor,
    EmptyDocumentError,
    FileNotFoundIngestionError,
    FileValidationError,
    UnsupportedFileTypeError,
    extract_text_from_docx,
    extract_text_from_pdf,
    extract_text_from_txt,
    ingest_document,
    ingest_documents,
)


class _DummyOCRProvider:
    """Mock OCR provider to verify OCR extension hook without external binaries."""

    def __init__(self, text_to_return: str = "OCR extracted clause: Termination notice is 30 days.") -> None:
        self.calls: list[tuple[int, int]] = []
        self.text_to_return = text_to_return

    def extract_page_text(self, page_image_bytes: bytes, page_number: int) -> str:
        self.calls.append((page_number, len(page_image_bytes)))
        return self.text_to_return


def _create_image_only_pdf(path: Path) -> None:
    """Create a 1-page PDF containing an embedded raster image and no text layer."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pix.clear_with(200)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 150, 150), pixmap=pix)
    doc.save(path)
    doc.close()


def test_ingest_sample_pdf_preserves_pages_and_metadata() -> None:
    pdf_path = PROJECT_ROOT / "sample_documents" / "employment.pdf"
    doc = ingest_document(pdf_path)

    assert doc.metadata.file_type == "pdf"
    assert doc.metadata.filename == "employment.pdf"
    assert doc.metadata.total_pages == 2
    assert doc.metadata.is_scanned_pdf is False
    assert doc.metadata.ocr_required is False
    assert doc.metadata.source_metadata.get("title") == "Sample Employment Agreement"
    assert doc.pages[0].page_number == 1
    assert "COMPENSATION AND PAYMENT TERMS" in doc.pages[0].text
    assert doc.pages[1].page_number == 2
    assert "GOVERNING LAW" in doc.pages[1].text


def test_backward_compatible_extract_text_from_pdf() -> None:
    pdf_path = PROJECT_ROOT / "sample_documents" / "employment.pdf"
    pages = extract_text_from_pdf(pdf_path)
    assert len(pages) == 2
    assert pages[0]["page_number"] == 1
    assert "EMPLOYMENT AGREEMENT" in pages[0]["text"]


def test_ingest_sample_docx_preserves_tables_page_breaks_and_metadata() -> None:
    docx_path = PROJECT_ROOT / "sample_documents" / "nda.docx"
    doc = ingest_document(docx_path)

    assert doc.metadata.file_type == "docx"
    assert doc.metadata.total_pages == 2
    assert doc.metadata.source_metadata.get("title") == "Mutual Non-Disclosure Agreement"
    assert "Confidentiality Survival | 5 Years" in doc.pages[0].text
    assert "State of New York" in doc.pages[1].text

    legacy_pages = extract_text_from_docx(docx_path)
    assert len(legacy_pages) == 2


def test_ingest_sample_txt_and_encodings(tmp_path: Path) -> None:
    sample_txt = PROJECT_ROOT / "sample_documents" / "service_agreement.txt"
    doc = ingest_document(sample_txt)
    assert doc.metadata.file_type == "txt"
    assert doc.metadata.total_pages == 1
    assert "Limitation of Liability" in doc.pages[0].text

    # Test cp1252 fallback + form-feed page splitting
    cp1252_file = tmp_path / "legacy_contract.txt"
    cp1252_file.write_bytes("Clause 1 \u2013 Payment\fClause 2 \u2013 Termination".encode("cp1252"))
    cp_doc = ingest_document(cp1252_file)
    assert cp_doc.metadata.total_pages == 2
    assert cp_doc.metadata.source_metadata["encoding"] == "cp1252"
    assert "Clause 1 \u2013 Payment" in cp_doc.pages[0].text
    assert "Clause 2 \u2013 Termination" in cp_doc.pages[1].text

    legacy_pages = extract_text_from_txt(cp1252_file)
    assert len(legacy_pages) == 2


def test_scanned_pdf_detection_and_ocr_hook(tmp_path: Path) -> None:
    scanned_pdf = tmp_path / "scanned_contract.pdf"
    _create_image_only_pdf(scanned_pdf)

    # Without OCR provider: flagged as scanned
    doc_no_ocr = ingest_document(scanned_pdf)
    assert doc_no_ocr.metadata.is_scanned_pdf is True
    assert doc_no_ocr.metadata.ocr_required is True
    assert doc_no_ocr.metadata.scanned_pages == [1]
    assert doc_no_ocr.pages[0].has_images is True
    assert doc_no_ocr.pages[0].is_scanned_likely is True

    # With OCR provider: hook is invoked and text is populated
    ocr = _DummyOCRProvider()
    doc_with_ocr = ingest_document(scanned_pdf, ocr_provider=ocr)
    assert len(ocr.calls) == 1
    assert ocr.calls[0][0] == 1
    assert ocr.calls[0][1] > 0
    assert doc_with_ocr.metadata.is_scanned_pdf is False
    assert doc_with_ocr.metadata.ocr_required is False
    assert doc_with_ocr.pages[0].extraction_method == "ocr"
    assert "Termination notice is 30 days" in doc_with_ocr.pages[0].text


def test_validation_and_corrupted_file_errors(tmp_path: Path) -> None:
    # Missing file
    with pytest.raises(FileNotFoundIngestionError):
        ingest_document(tmp_path / "does_not_exist.pdf")

    # Directory instead of file
    with pytest.raises(FileValidationError):
        ingest_document(tmp_path)

    # Unsupported extension
    bad_ext = tmp_path / "notes.md"
    bad_ext.write_text("# Not supported", encoding="utf-8")
    with pytest.raises(UnsupportedFileTypeError):
        ingest_document(bad_ext)

    # Empty 0-byte file
    empty_file = tmp_path / "empty.txt"
    empty_file.write_bytes(b"")
    with pytest.raises(FileValidationError):
        ingest_document(empty_file)

    # Whitespace-only TXT
    ws_txt = tmp_path / "whitespace.txt"
    ws_txt.write_text("   \n\t  ", encoding="utf-8")
    with pytest.raises(EmptyDocumentError):
        ingest_document(ws_txt)

    # Binary content in TXT
    bin_txt = tmp_path / "binary.txt"
    bin_txt.write_bytes(b"hello\x00world")
    with pytest.raises(FileValidationError):
        ingest_document(bin_txt)

    # File exceeds size limit
    big_txt = tmp_path / "large.txt"
    big_txt.write_text("A" * 2048, encoding="utf-8")
    ingestor = DocumentIngestor(max_size_bytes=512)
    with pytest.raises(FileValidationError):
        ingestor.ingest(big_txt)

    # Corrupted PDF
    bad_pdf = tmp_path / "corrupted.pdf"
    bad_pdf.write_bytes(b"Not actually a PDF")
    with pytest.raises(CorruptedDocumentError):
        ingest_document(bad_pdf)

    # Corrupted DOCX
    bad_docx = tmp_path / "corrupted.docx"
    bad_docx.write_bytes(b"PK\x03\x04corrupted_zip")
    with pytest.raises(CorruptedDocumentError):
        ingest_document(bad_docx)

    # Empty DOCX (valid docx with no text)
    empty_docx = tmp_path / "empty.docx"
    docx.Document().save(empty_docx)
    with pytest.raises(EmptyDocumentError):
        ingest_document(empty_docx)


def test_encrypted_pdf_raises_corrupted_error(tmp_path: Path) -> None:
    enc_pdf = tmp_path / "encrypted.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential protected text")
    doc.save(
        enc_pdf,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner123",
        user_pw="user123",
    )
    doc.close()

    with pytest.raises(CorruptedDocumentError):
        ingest_document(enc_pdf)


def test_batch_ingestion_supports_multiple_documents(tmp_path: Path) -> None:
    sample_dir = PROJECT_ROOT / "sample_documents"
    bad_pdf = tmp_path / "broken.pdf"
    bad_pdf.write_bytes(b"%PDF-1.4\n%%corrupt")

    result = ingest_documents(
        [
            sample_dir / "employment.pdf",
            sample_dir / "nda.docx",
            sample_dir / "service_agreement.txt",
            bad_pdf,
        ]
    )

    assert result.total_processed == 4
    assert len(result.succeeded) == 3
    assert len(result.failed) == 1
    assert result.failed[0].error_type == "CorruptedDocumentError"
