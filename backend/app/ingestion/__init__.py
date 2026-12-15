"""Document ingestion package supporting PDF, DOCX, and TXT files."""

from app.ingestion.exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
    FileNotFoundIngestionError,
    FileValidationError,
    IngestionError,
    UnsupportedFileTypeError,
)
from app.ingestion.extractor import (
    DocumentIngestor,
    extract_text_from_docx,
    extract_text_from_pdf,
    extract_text_from_txt,
    ingest_document,
    ingest_documents,
)
from app.ingestion.models import (
    BatchIngestionResult,
    DocumentMetadata,
    ExtractedPage,
    FailedDocument,
    IngestedDocument,
)
from app.ingestion.ocr import NoOpOCRProvider, OCRProvider
from app.ingestion.validator import ValidatedFile, validate_file

__all__ = [
    "BatchIngestionResult",
    "CorruptedDocumentError",
    "DocumentIngestor",
    "DocumentMetadata",
    "EmptyDocumentError",
    "ExtractedPage",
    "FailedDocument",
    "FileNotFoundIngestionError",
    "FileValidationError",
    "IngestedDocument",
    "IngestionError",
    "NoOpOCRProvider",
    "OCRProvider",
    "UnsupportedFileTypeError",
    "ValidatedFile",
    "extract_text_from_docx",
    "extract_text_from_pdf",
    "extract_text_from_txt",
    "ingest_document",
    "ingest_documents",
    "validate_file",
]
