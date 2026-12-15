"""Pydantic models for preprocessed legal documents and paragraphs."""

from pydantic import BaseModel, Field

from app.ingestion.models import DocumentMetadata


class PreprocessedParagraph(BaseModel):
    """Cleaned paragraph or heading block with original raw text and locators."""

    paragraph_index: int = Field(..., ge=1)
    page_number: int | None = Field(default=None, ge=1)
    source_page_number: int = Field(..., ge=1)
    cleaned_text: str
    raw_text: str
    is_heading: bool = False
    clause_number: str | None = None
    section_heading: str | None = None


class PreprocessedPage(BaseModel):
    """Cleaned page preserving original extracted text for source evidence."""

    page_number: int | None = Field(default=None, ge=1)
    source_page_number: int = Field(..., ge=1)
    raw_text: str
    cleaned_text: str
    paragraphs: list[PreprocessedParagraph] = Field(default_factory=list)
    removed_headers_footers: list[str] = Field(default_factory=list)


class PreprocessedDocument(BaseModel):
    """Complete preprocessed document preserving page numbers, metadata, and raw evidence."""

    metadata: DocumentMetadata
    pages: list[PreprocessedPage] = Field(default_factory=list)
    removed_headers_footers: list[str] = Field(default_factory=list)

    @property
    def full_cleaned_text(self) -> str:
        """Join cleaned page texts in reading order."""
        return "\n\n".join(page.cleaned_text for page in self.pages if page.cleaned_text)

    @property
    def full_raw_text(self) -> str:
        """Join original extracted page texts in reading order."""
        return "\n\n".join(page.raw_text for page in self.pages if page.raw_text)

    @property
    def all_paragraphs(self) -> list[PreprocessedParagraph]:
        """Flatten all preprocessed paragraphs in document order."""
        items: list[PreprocessedParagraph] = []
        for page in self.pages:
            items.extend(page.paragraphs)
        return items
