"""File validation utilities for supported legal document formats."""

import hashlib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.config import settings
from app.ingestion.exceptions import (
    CorruptedDocumentError,
    FileNotFoundIngestionError,
    FileValidationError,
    UnsupportedFileTypeError,
)

SupportedFileType = Literal["pdf", "docx", "txt"]


@dataclass(frozen=True)
class ValidatedFile:
    """Validated file details returned prior to extraction."""

    path: Path
    filename: str
    file_type: SupportedFileType
    size_bytes: int
    sha256: str


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest in chunks without loading large files into memory."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_file(
    file_path: str | Path,
    *,
    max_size_bytes: int | None = None,
    allowed_extensions: tuple[str, ...] | None = None,
) -> ValidatedFile:
    """Validate that a file exists, is supported, within size limits, and structurally valid."""
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundIngestionError(f"Document not found: {path}")
    if not path.is_file():
        raise FileValidationError(f"Path is not a regular file: {path}")

    allowed = tuple(ext.lower() for ext in (allowed_extensions or settings.ALLOWED_EXTENSIONS))
    ext = path.suffix.lower()
    if ext not in allowed:
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{ext or 'none'}'. Allowed types: {', '.join(allowed)}"
        )

    size_bytes = path.stat().st_size
    if size_bytes == 0:
        raise FileValidationError(f"File is empty (0 bytes): {path.name}")

    limit = max_size_bytes if max_size_bytes is not None else settings.max_file_size_bytes
    if size_bytes > limit:
        raise FileValidationError(
            f"File '{path.name}' ({size_bytes} bytes) exceeds maximum allowed size ({limit} bytes)."
        )

    _validate_file_signature(path, ext)
    file_type: SupportedFileType = ext.lstrip(".")  # type: ignore[assignment]

    return ValidatedFile(
        path=path.resolve(),
        filename=path.name,
        file_type=file_type,
        size_bytes=size_bytes,
        sha256=compute_sha256(path),
    )


def _validate_file_signature(path: Path, ext: str) -> None:
    """Check basic file format signatures to fail fast on spoofed or corrupted files."""
    with path.open("rb") as fh:
        header = fh.read(1024)

    if ext == ".pdf":
        # Some valid PDFs have a leading BOM or whitespace before %PDF-
        if b"%PDF-" not in header:
            raise CorruptedDocumentError(
                f"Invalid PDF header in '{path.name}'. The file may be corrupted or not a PDF."
            )
    elif ext == ".docx":
        if not zipfile.is_zipfile(path):
            raise CorruptedDocumentError(
                f"Invalid DOCX archive in '{path.name}'. The file may be corrupted or not a DOCX."
            )
        try:
            with zipfile.ZipFile(path, "r") as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise CorruptedDocumentError(
                        f"'{path.name}' is a ZIP archive but not a valid DOCX document."
                    )
        except zipfile.BadZipFile as exc:
            raise CorruptedDocumentError(f"Corrupted DOCX file '{path.name}': {exc}") from exc
    elif ext == ".txt":
        if b"\x00" in header:
            raise FileValidationError(
                f"'{path.name}' appears to contain binary data rather than plain text."
            )
