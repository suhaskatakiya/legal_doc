"""Custom exceptions for document ingestion and validation."""


class IngestionError(Exception):
    """Base exception for all document ingestion errors."""


class FileNotFoundIngestionError(IngestionError):
    """Raised when the target document path does not exist."""


class UnsupportedFileTypeError(IngestionError):
    """Raised when the file extension or format is not supported."""


class FileValidationError(IngestionError):
    """Raised when a file fails size, integrity, or content validation."""


class CorruptedDocumentError(IngestionError):
    """Raised when a document cannot be parsed or is password-protected."""


class EmptyDocumentError(IngestionError):
    """Raised when a document contains no extractable text or visual pages."""
