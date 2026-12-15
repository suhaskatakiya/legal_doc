"""Document extraction for PDF, DOCX, and TXT files with metadata and OCR hooks."""

from pathlib import Path
from typing import Any

import docx
import pymupdf
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.config import settings
from app.ingestion.exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
    IngestionError,
)
from app.ingestion.models import (
    BatchIngestionResult,
    DocumentMetadata,
    ExtractedPage,
    FailedDocument,
    IngestedDocument,
)
from app.ingestion.ocr import OCRProvider
from app.ingestion.validator import ValidatedFile, validate_file

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _build_page(
    page_number: int,
    text: str,
    *,
    has_images: bool = False,
    image_count: int = 0,
    is_scanned_likely: bool = False,
    extraction_method: str = "native_text",
) -> ExtractedPage:
    cleaned = text.strip("\x00")
    words = cleaned.split()
    return ExtractedPage(
        page_number=page_number,
        text=cleaned,
        char_count=len(cleaned.strip()),
        word_count=len(words),
        has_images=has_images,
        image_count=image_count,
        is_scanned_likely=is_scanned_likely,
        extraction_method=extraction_method,  # type: ignore[arg-type]
    )


def _extract_pdf(
    validated: ValidatedFile,
    *,
    scanned_min_chars: int,
    ocr_provider: OCRProvider | None = None,
) -> tuple[list[ExtractedPage], dict[str, Any]]:
    """Extract per-page text, images count, scanned status, and metadata from a PDF."""
    pages: list[ExtractedPage] = []
    source_metadata: dict[str, Any] = {}

    try:
        with pymupdf.open(validated.path) as doc:
            if doc.is_encrypted:
                raise CorruptedDocumentError(
                    f"PDF '{validated.filename}' is encrypted/password-protected."
                )
            if doc.page_count == 0:
                raise EmptyDocumentError(f"PDF '{validated.filename}' contains 0 pages.")

            raw_meta = doc.metadata or {}
            source_metadata = {
                k: v for k, v in raw_meta.items() if isinstance(v, str) and v.strip()
            }

            for page_number, page in enumerate(doc, start=1):
                text = page.get_text("text") or ""
                images = page.get_images(full=False)
                image_count = len(images)
                has_images = image_count > 0

                non_ws_len = len(text.strip())
                is_scanned_likely = non_ws_len < scanned_min_chars and (has_images or non_ws_len == 0)
                extraction_method = "native_text"

                if is_scanned_likely and ocr_provider is not None:
                    pixmap = page.get_pixmap(dpi=200)
                    ocr_text = ocr_provider.extract_page_text(pixmap.tobytes("png"), page_number)
                    if ocr_text and ocr_text.strip():
                        text = ocr_text
                        extraction_method = "ocr"
                        is_scanned_likely = False

                pages.append(
                    _build_page(
                        page_number=page_number,
                        text=text,
                        has_images=has_images,
                        image_count=image_count,
                        is_scanned_likely=is_scanned_likely,
                        extraction_method=extraction_method,
                    )
                )
    except IngestionError:
        raise
    except Exception as exc:
        raise CorruptedDocumentError(
            f"Failed to read PDF '{validated.filename}': {exc}"
        ) from exc

    has_any_text = any(p.char_count > 0 for p in pages)
    has_any_images = any(p.has_images for p in pages)
    if not has_any_text and not has_any_images:
        raise EmptyDocumentError(f"PDF '{validated.filename}' contains no extractable text or images.")

    return pages, source_metadata


def _paragraph_has_page_break(paragraph_el: CT_P) -> bool:
    """Detect explicit page breaks inside a DOCX paragraph XML element."""
    for br in paragraph_el.findall(f".//{_W_NS}br"):
        if br.get(f"{_W_NS}type") == "page":
            return True
    return paragraph_el.find(f".//{_W_NS}lastRenderedPageBreak") is not None


def _extract_docx(validated: ValidatedFile) -> tuple[list[ExtractedPage], dict[str, Any], bool]:
    """Extract paragraphs and tables from a DOCX file, preserving explicit page breaks."""
    try:
        document = docx.Document(str(validated.path))
    except Exception as exc:
        raise CorruptedDocumentError(
            f"Failed to read DOCX '{validated.filename}': {exc}"
        ) from exc

    props = document.core_properties
    source_metadata: dict[str, Any] = {}
    for attr in ("title", "author", "subject", "category", "comments"):
        val = getattr(props, attr, None)
        if isinstance(val, str) and val.strip():
            source_metadata[attr] = val.strip()
    if props.created:
        source_metadata["created"] = props.created.isoformat()
    if props.modified:
        source_metadata["modified"] = props.modified.isoformat()

    page_blocks: list[list[str]] = [[]]
    found_explicit_page_break = False

    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, document)
            text = para.text.strip()
            has_break = _paragraph_has_page_break(child)
            if text:
                page_blocks[-1].append(text)
            if has_break:
                found_explicit_page_break = True
                page_blocks.append([])
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            rows_text = []
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(cells):
                    rows_text.append(" | ".join(cells))
            if rows_text:
                page_blocks[-1].append("\n".join(rows_text))

    # Drop trailing empty page created by a trailing page break
    while len(page_blocks) > 1 and not page_blocks[-1]:
        page_blocks.pop()

    pages = [
        _build_page(page_number=idx, text="\n\n".join(blocks))
        for idx, blocks in enumerate(page_blocks, start=1)
        if blocks or len(page_blocks) == 1
    ]

    # Renumber sequentially after filtering any empty intermediate break pages
    pages = [page.model_copy(update={"page_number": idx}) for idx, page in enumerate(pages, start=1)]

    if not any(p.char_count > 0 for p in pages):
        raise EmptyDocumentError(f"DOCX '{validated.filename}' contains no extractable text.")

    return pages, source_metadata, found_explicit_page_break


def _decode_text_bytes(raw: bytes, filename: str) -> tuple[str, str]:
    """Decode text bytes trying common encodings cleanly."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise CorruptedDocumentError(f"Unable to decode text file '{filename}' with supported encodings.")


def _extract_txt(validated: ValidatedFile) -> tuple[list[ExtractedPage], dict[str, Any], bool]:
    """Extract text from a TXT file, splitting on form-feed page breaks if present."""
    raw = validated.path.read_bytes()
    text, encoding = _decode_text_bytes(raw, validated.filename)

    if not text.strip():
        raise EmptyDocumentError(f"TXT '{validated.filename}' contains no readable text.")

    has_form_feed = "\f" in text
    raw_pages = text.split("\f") if has_form_feed else [text]
    pages = [
        _build_page(page_number=idx, text=segment.strip())
        for idx, segment in enumerate(raw_pages, start=1)
        if segment.strip()
    ]
    pages = [page.model_copy(update={"page_number": idx}) for idx, page in enumerate(pages, start=1)]

    return pages, {"encoding": encoding}, has_form_feed


class DocumentIngestor:
    """Modular document ingestion service for PDF, DOCX, and TXT legal documents."""

    def __init__(
        self,
        *,
        max_size_bytes: int | None = None,
        scanned_min_chars: int | None = None,
        ocr_provider: OCRProvider | None = None,
    ) -> None:
        self.max_size_bytes = max_size_bytes or settings.max_file_size_bytes
        self.scanned_min_chars = (
            scanned_min_chars
            if scanned_min_chars is not None
            else settings.SCANNED_PDF_MIN_CHARS_PER_PAGE
        )
        self.ocr_provider = ocr_provider

    def ingest(self, file_path: str | Path) -> IngestedDocument:
        """Validate and extract pages and metadata from a single supported document."""
        validated = validate_file(file_path, max_size_bytes=self.max_size_bytes)

        if validated.file_type == "pdf":
            pages, source_metadata = _extract_pdf(
                validated,
                scanned_min_chars=self.scanned_min_chars,
                ocr_provider=self.ocr_provider,
            )
            has_reliable_pagination = True
        elif validated.file_type == "docx":
            pages, source_metadata, has_reliable_pagination = _extract_docx(validated)
        else:
            pages, source_metadata, has_reliable_pagination = _extract_txt(validated)

        scanned_pages = [page.page_number for page in pages if page.is_scanned_likely]
        is_scanned_pdf = validated.file_type == "pdf" and len(scanned_pages) > 0
        total_chars = sum(page.char_count for page in pages)
        total_words = sum(page.word_count for page in pages)

        metadata = DocumentMetadata(
            filename=validated.filename,
            file_path=str(validated.path),
            file_type=validated.file_type,
            file_size_bytes=validated.size_bytes,
            sha256=validated.sha256,
            total_pages=len(pages),
            has_reliable_pagination=has_reliable_pagination,
            total_chars=total_chars,
            total_words=total_words,
            is_scanned_pdf=is_scanned_pdf,
            ocr_required=is_scanned_pdf and total_chars < self.scanned_min_chars * len(pages),
            scanned_pages=scanned_pages,
            source_metadata=source_metadata,
        )
        return IngestedDocument(metadata=metadata, pages=pages)

    def ingest_many(self, file_paths: list[str | Path]) -> BatchIngestionResult:
        """Ingest multiple documents, isolating per-file failures."""
        result = BatchIngestionResult()
        for path in file_paths:
            try:
                result.succeeded.append(self.ingest(path))
            except IngestionError as exc:
                result.failed.append(
                    FailedDocument(
                        file_path=str(path),
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                    )
                )
        return result


def ingest_document(
    file_path: str | Path,
    *,
    ocr_provider: OCRProvider | None = None,
) -> IngestedDocument:
    """Convenience function to ingest a single document."""
    return DocumentIngestor(ocr_provider=ocr_provider).ingest(file_path)


def ingest_documents(
    file_paths: list[str | Path],
    *,
    ocr_provider: OCRProvider | None = None,
) -> BatchIngestionResult:
    """Convenience function to ingest multiple documents."""
    return DocumentIngestor(ocr_provider=ocr_provider).ingest_many(file_paths)


def extract_text_from_pdf(file_path: str | Path) -> list[dict[str, Any]]:
    """Backward-compatible PDF page extractor returning dicts with page_number and text."""
    validated = validate_file(file_path, allowed_extensions=(".pdf",))
    pages, _ = _extract_pdf(
        validated,
        scanned_min_chars=settings.SCANNED_PDF_MIN_CHARS_PER_PAGE,
    )
    return [page.model_dump() for page in pages]


def extract_text_from_docx(file_path: str | Path) -> list[dict[str, Any]]:
    """Extract pages/sections from a DOCX file as dictionaries."""
    validated = validate_file(file_path, allowed_extensions=(".docx",))
    pages, _, _ = _extract_docx(validated)
    return [page.model_dump() for page in pages]


def extract_text_from_txt(file_path: str | Path) -> list[dict[str, Any]]:
    """Extract pages/text from a TXT file as dictionaries."""
    validated = validate_file(file_path, allowed_extensions=(".txt",))
    pages, _, _ = _extract_txt(validated)
    return [page.model_dump() for page in pages]
