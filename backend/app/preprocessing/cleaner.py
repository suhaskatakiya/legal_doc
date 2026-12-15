"""Text preprocessing for legal documents preserving structure and source evidence."""

import math
import re
import unicodedata

from app.ingestion.models import IngestedDocument
from app.preprocessing.models import (
    PreprocessedDocument,
    PreprocessedPage,
    PreprocessedParagraph,
)

_LIGATURE_MAP = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\u00a0": " ",
        "\u2002": " ",
        "\u2003": " ",
        "\u2004": " ",
        "\u2005": " ",
        "\u2006": " ",
        "\u2007": " ",
        "\u2008": " ",
        "\u2009": " ",
        "\u200a": " ",
        "\u202f": " ",
        "\u205f": " ",
        "\u3000": " ",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u200b": "",
        "\u200c": "",
        "\u200d": "",
        "\ufeff": "",
        "\u00ad": "",
    }
)

_CLAUSE_START_RE = re.compile(
    r"^(?:"
    r"(?:ARTICLE|SECTION|CLAUSE|SCHEDULE|EXHIBIT|APPENDIX)\s+[IVXLC\d]+(?:\.\d+)*[:.\-]?\b"
    r"|\d+(?:\.\d+){0,4}\.(?!\d)"
    r"|\d+(?:\.\d+){1,4}\b"
    r"|\([a-zA-Z0-9ivxIVX]{1,4}\)"
    r"|[a-zA-Z]\)"
    r"|[•●▪\-]\s+"
    r")",
    re.IGNORECASE,
)

_NUMBERED_CLAUSE_ID_RE = re.compile(
    r"^((?:ARTICLE|SECTION|CLAUSE)\s+[IVXLC\d]+(?:\.\d+)*|\d+(?:\.\d+){0,4}\.?|\([a-zA-Z0-9ivxIVX]{1,4}\))(?:\s|$)",
    re.IGNORECASE,
)

_PAGE_BOILERPLATE_RE = re.compile(
    r"^(?:"
    r"page\s+\d+(?:\s+of\s+\d+)?"
    r"|-\s*\d+\s*-"
    r"|\d{1,4}"
    r")$",
    re.IGNORECASE,
)


def normalize_unicode(text: str) -> str:
    """Normalize Unicode while preserving legal symbols, currency, percentages, and punctuation."""
    if not text:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.translate(_LIGATURE_MAP)
    return unicodedata.normalize("NFC", normalized)


def normalize_whitespace(text: str) -> str:
    """Normalize horizontal whitespace and collapse excessive blank lines."""
    if not text:
        return ""
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    collapsed = "\n".join(lines)
    collapsed = re.sub(r"\n{3,}", "\n\n", collapsed)
    return collapsed.strip()


def extract_clause_number(text: str) -> str | None:
    """Return leading legal clause identifier (e.g., '1.', '2.1', '(a)', 'Article IV') if present."""
    stripped = text.strip()
    match = _NUMBERED_CLAUSE_ID_RE.match(stripped)
    if not match:
        return None
    candidate = match.group(1).strip()
    # Guard against matching standalone numbers/years like "2026"
    if candidate.isdigit() and len(candidate) >= 4:
        return None
    return candidate


def is_heading_line(line: str) -> bool:
    """Identify section titles and legal headings conservatively."""
    stripped = line.strip()
    if not stripped or len(stripped) > 120:
        return False

    # Reject lines that clearly look like full sentences
    if stripped.endswith(".") and not re.match(r"^(?:ARTICLE|SECTION)\b", stripped, re.IGNORECASE):
        if len(stripped.split()) > 6:
            return False

    if re.match(r"^(?:ARTICLE|SECTION|SCHEDULE|EXHIBIT|APPENDIX)\s+[IVXLC\d]+", stripped, re.IGNORECASE):
        return True

    # Numbered heading like "1. POSITION AND DUTIES" or "1. Scope of Services"
    num_heading = re.match(r"^(\d+(?:\.\d+){0,3}\.?)\s+([A-Za-z].+)$", stripped)
    if num_heading:
        title_part = num_heading.group(2).strip()
        words = title_part.split()
        if 1 <= len(words) <= 10 and not title_part.endswith((".", ";", ",")):
            if title_part.isupper() or sum(1 for w in words if w[0].isupper()) >= max(1, len(words) // 2):
                return True

    # Short ALL-CAPS heading with letters (e.g., "EMPLOYMENT AGREEMENT", "CONFIDENTIALITY")
    alpha_chars = [c for c in stripped if c.isalpha()]
    if alpha_chars and len(stripped.split()) <= 10 and stripped == stripped.upper():
        if not re.search(r"[$%]", stripped):
            return True

    return False


def _starts_structural_block(line: str) -> bool:
    """Return True if a line begins a heading, numbered clause, subclause, bullet, or table row."""
    stripped = line.strip()
    if not stripped:
        return False
    if is_heading_line(stripped):
        return True
    if "|" in stripped and stripped.count("|") >= 1:
        return True
    return _CLAUSE_START_RE.match(stripped) is not None


def _reconstruct_paragraphs(page_text: str) -> list[tuple[str, str]]:
    """
    Split text into cleaned paragraph tuples of (cleaned_paragraph, raw_paragraph)
    while preserving paragraph boundaries, headings, clause starts, and table rows.
    """
    if not page_text.strip():
        return []

    raw_blocks = re.split(r"\n\s*\n", page_text.strip())
    paragraphs: list[tuple[str, str]] = []

    for block in raw_blocks:
        raw_lines = [line for line in block.split("\n") if line.strip()]
        if not raw_lines:
            continue

        grouped_cleaned: list[list[str]] = []
        grouped_raw: list[list[str]] = []

        for raw_line in raw_lines:
            cleaned_line = re.sub(r"[ \t]+", " ", raw_line).strip()
            if not cleaned_line:
                continue

            if not grouped_cleaned:
                grouped_cleaned.append([cleaned_line])
                grouped_raw.append([raw_line])
                continue

            prev_is_heading = is_heading_line(grouped_cleaned[-1][-1])
            curr_starts_block = _starts_structural_block(cleaned_line)
            prev_is_table = "|" in grouped_cleaned[-1][-1]
            curr_is_table = "|" in cleaned_line

            if prev_is_heading or curr_starts_block or prev_is_table or curr_is_table:
                grouped_cleaned.append([cleaned_line])
                grouped_raw.append([raw_line])
            else:
                grouped_cleaned[-1].append(cleaned_line)
                grouped_raw[-1].append(raw_line)

        for clean_lines, orig_lines in zip(grouped_cleaned, grouped_raw):
            if len(clean_lines) == 1 or "|" in clean_lines[0]:
                cleaned_para = "\n".join(clean_lines)
            else:
                cleaned_para = " ".join(clean_lines)
            raw_para = "\n".join(orig_lines)
            paragraphs.append((cleaned_para, raw_para))

    return paragraphs


def _normalize_header_signature(line: str) -> str:
    """Normalize digits in candidate header/footer lines to match across page numbers."""
    collapsed = re.sub(r"[ \t]+", " ", line).strip().lower()
    return re.sub(r"\d+", "#", collapsed)


def _is_safe_boilerplate_candidate(line: str) -> bool:
    """Ensure candidate header/footer is short and does not look like a legal clause."""
    stripped = line.strip()
    if not stripped or len(stripped) > 90:
        return False
    if _PAGE_BOILERPLATE_RE.match(stripped):
        return True
    if _CLAUSE_START_RE.match(stripped):
        return False
    if re.search(r"[$%]", stripped):
        return False
    if len(stripped.split()) > 12:
        return False
    return True


def _strip_page_headers_footers(
    normalized_pages: list[str],
) -> tuple[list[str], list[list[str]], list[str]]:
    """Remove repeated non-substantive running headers/footers and page markers."""
    page_count = len(normalized_pages)
    if page_count == 0:
        return [], [], []

    split_pages = [p.split("\n") for p in normalized_pages]
    signature_pages: dict[str, set[int]] = {}

    for idx, lines in enumerate(split_pages):
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        candidates = non_empty[:2] + non_empty[-2:]
        for cand in candidates:
            if _is_safe_boilerplate_candidate(cand):
                sig = _normalize_header_signature(cand)
                signature_pages.setdefault(sig, set()).add(idx)

    threshold = max(3, math.ceil(page_count * 0.5)) if page_count >= 3 else page_count + 1
    repeated_sigs = {sig for sig, idxs in signature_pages.items() if len(idxs) >= threshold}

    cleaned_pages: list[str] = []
    per_page_removed: list[list[str]] = []
    all_removed: list[str] = []

    for lines in split_pages:
        non_empty_indices = [i for i, ln in enumerate(lines) if ln.strip()]
        edge_indices = set(non_empty_indices[:2] + non_empty_indices[-2:])
        kept_lines: list[str] = []
        removed_here: list[str] = []

        for idx, line in enumerate(lines):
            stripped = line.strip()
            is_edge = idx in edge_indices
            is_boilerplate_num = bool(stripped and _PAGE_BOILERPLATE_RE.match(stripped)) and page_count >= 2
            sig = _normalize_header_signature(stripped) if stripped else ""

            if is_edge and (is_boilerplate_num or sig in repeated_sigs):
                removed_here.append(stripped)
                if stripped not in all_removed:
                    all_removed.append(stripped)
            else:
                kept_lines.append(line)

        cleaned_pages.append("\n".join(kept_lines))
        per_page_removed.append(removed_here)

    return cleaned_pages, per_page_removed, all_removed


class TextPreprocessor:
    """Clean and structure ingested legal document text while preserving source evidence."""

    def __init__(self, *, strip_headers_footers: bool = True) -> None:
        self.strip_headers_footers = strip_headers_footers

    def clean_text(self, text: str) -> str:
        """Apply Unicode and whitespace normalization to a raw text string."""
        if not text:
            return ""
        normalized = normalize_unicode(text)
        return normalize_whitespace(normalized)

    def preprocess(self, document: IngestedDocument) -> PreprocessedDocument:
        """Preprocess all pages of an ingested document while preserving raw text and metadata."""
        raw_pages = [page.text for page in document.pages]
        unicode_pages = [normalize_unicode(raw) for raw in raw_pages]

        if self.strip_headers_footers:
            filtered_pages, per_page_removed, all_removed = _strip_page_headers_footers(
                unicode_pages
            )
        else:
            filtered_pages = unicode_pages
            per_page_removed = [[] for _ in unicode_pages]
            all_removed = []

        preprocessed_pages: list[PreprocessedPage] = []
        current_heading: str | None = None
        paragraph_counter = 0

        for ingested_page, filtered_text, removed_items in zip(
            document.pages, filtered_pages, per_page_removed
        ):
            normalized_page_text = normalize_whitespace(filtered_text)
            para_pairs = _reconstruct_paragraphs(filtered_text)
            page_num: int | None = (
                ingested_page.page_number if document.metadata.has_reliable_pagination else None
            )

            para_models: list[PreprocessedParagraph] = []
            for cleaned_para, raw_para in para_pairs:
                paragraph_counter += 1
                heading_flag = is_heading_line(cleaned_para)
                if heading_flag:
                    current_heading = cleaned_para
                clause_id = extract_clause_number(cleaned_para)

                para_models.append(
                    PreprocessedParagraph(
                        paragraph_index=paragraph_counter,
                        page_number=page_num,
                        source_page_number=ingested_page.page_number,
                        cleaned_text=cleaned_para,
                        raw_text=raw_para,
                        is_heading=heading_flag,
                        clause_number=clause_id,
                        section_heading=current_heading,
                    )
                )

            preprocessed_pages.append(
                PreprocessedPage(
                    page_number=page_num,
                    source_page_number=ingested_page.page_number,
                    raw_text=ingested_page.text,
                    cleaned_text=normalized_page_text,
                    paragraphs=para_models,
                    removed_headers_footers=removed_items,
                )
            )

        return PreprocessedDocument(
            metadata=document.metadata,
            pages=preprocessed_pages,
            removed_headers_footers=all_removed,
        )

    def preprocess_many(
        self, documents: list[IngestedDocument]
    ) -> list[PreprocessedDocument]:
        """Preprocess multiple ingested documents in sequence."""
        return [self.preprocess(doc) for doc in documents]


def preprocess_document(
    document: IngestedDocument, *, strip_headers_footers: bool = True
) -> PreprocessedDocument:
    """Convenience wrapper to preprocess a single ingested document."""
    return TextPreprocessor(strip_headers_footers=strip_headers_footers).preprocess(document)


def preprocess_documents(
    documents: list[IngestedDocument], *, strip_headers_footers: bool = True
) -> list[PreprocessedDocument]:
    """Convenience wrapper to preprocess multiple ingested documents."""
    return TextPreprocessor(strip_headers_footers=strip_headers_footers).preprocess_many(
        documents
    )
