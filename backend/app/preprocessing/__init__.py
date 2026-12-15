"""Text preprocessing package for legal documents."""

from app.preprocessing.cleaner import (
    TextPreprocessor,
    extract_clause_number,
    is_heading_line,
    normalize_unicode,
    normalize_whitespace,
    preprocess_document,
    preprocess_documents,
)
from app.preprocessing.models import (
    PreprocessedDocument,
    PreprocessedPage,
    PreprocessedParagraph,
)

__all__ = [
    "PreprocessedDocument",
    "PreprocessedPage",
    "PreprocessedParagraph",
    "TextPreprocessor",
    "extract_clause_number",
    "is_heading_line",
    "normalize_unicode",
    "normalize_whitespace",
    "preprocess_document",
    "preprocess_documents",
]
