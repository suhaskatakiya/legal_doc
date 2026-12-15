"""OCR extension interface for scanned PDF ingestion."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class OCRProvider(Protocol):
    """Protocol for pluggable OCR engines (e.g., Tesseract, PaddleOCR, Vision API)."""

    def extract_page_text(self, page_image_bytes: bytes, page_number: int) -> str:
        """Extract text from a rendered PNG image of a single document page."""
        ...


class NoOpOCRProvider:
    """Default placeholder when no OCR backend is configured."""

    def extract_page_text(self, page_image_bytes: bytes, page_number: int) -> str:
        return ""
