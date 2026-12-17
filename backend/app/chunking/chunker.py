"""Legal-aware document chunker preserving clauses, headings, and page locators."""

import re

from app.chunking.models import ChunkMetadata, ChunkingResult, DocumentChunk
from app.config import settings
from app.ingestion.models import DocumentMetadata
from app.preprocessing.cleaner import extract_clause_number, normalize_unicode, normalize_whitespace
from app.preprocessing.models import PreprocessedDocument, PreprocessedParagraph

_ABBREVIATIONS = (
    "Inc.",
    "Corp.",
    "Ltd.",
    "LLC.",
    "Co.",
    "No.",
    "Sec.",
    "Art.",
    "Cl.",
    "Par.",
    "Para.",
    "Dr.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "Prof.",
    "U.S.",
    "e.g.",
    "i.e.",
    "vs.",
    "v.",
    "etc.",
    "et al.",
)

_SUBCLAUSE_SPLIT_RE = re.compile(r"(?=\n|\s+(?=\([a-zA-Z0-9ivxIVX]{1,4}\)\s))")


def _split_sentences_safe(text: str) -> list[str]:
    """Split text into sentences while protecting common legal abbreviations and decimals."""
    if not text.strip():
        return []

    protected = text
    placeholders: dict[str, str] = {}
    for idx, abbr in enumerate(_ABBREVIATIONS):
        token = f"__ABBR_{idx}__"
        if abbr in protected:
            protected = protected.replace(abbr, token)
            placeholders[token] = abbr

    # Protect decimal numbers and section numbers like 1.5, 2.1.3, $1.25
    decimal_matches = list(re.finditer(r"\d+\.\d+(?:\.\d+)*", protected))
    for idx, match in enumerate(reversed(decimal_matches)):
        token = f"__DEC_{idx}__"
        val = match.group(0)
        placeholders[token] = val
        protected = protected[: match.start()] + token + protected[match.end() :]

    raw_parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[\"'“])", protected)
    sentences: list[str] = []
    for part in raw_parts:
        restored = part
        for token, original in placeholders.items():
            restored = restored.replace(token, original)
        cleaned = restored.strip()
        if cleaned:
            sentences.append(cleaned)
    return sentences or [text.strip()]


def _split_by_words(text: str, max_size: int, overlap: int) -> list[str]:
    """Split a long string on word boundaries (falling back to char slicing if needed)."""
    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    current_words: list[str] = []
    current_len = 0

    for word in words:
        if len(word) > max_size:
            if current_words:
                chunks.append(" ".join(current_words))
                current_words = []
                current_len = 0
            step = max(1, max_size - overlap)
            for start in range(0, len(word), step):
                piece = word[start : start + max_size]
                if piece:
                    chunks.append(piece)
                if start + max_size >= len(word):
                    break
            continue

        added = len(word) if not current_words else len(word) + 1
        if current_len + added <= max_size:
            current_words.append(word)
            current_len += added
        else:
            chunk_text = " ".join(current_words)
            chunks.append(chunk_text)

            # Build word-aligned overlap from the end of the emitted chunk
            if overlap > 0:
                overlap_words: list[str] = []
                overlap_len = 0
                for prev_w in reversed(current_words):
                    w_len = len(prev_w) if not overlap_words else len(prev_w) + 1
                    if overlap_len + w_len <= overlap and overlap_len + w_len + len(word) + 1 <= max_size:
                        overlap_words.insert(0, prev_w)
                        overlap_len += w_len
                    else:
                        break
                current_words = [*overlap_words, word]
                current_len = sum(len(w) for w in current_words) + max(0, len(current_words) - 1)
            else:
                current_words = [word]
                current_len = len(word)

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks


def _pack_units_with_overlap(units: list[str], max_size: int, overlap: int) -> list[str]:
    """Pack atomic text units into chunks <= max_size with word/unit-aligned overlap."""
    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for unit in units:
        unit = unit.strip()
        if not unit:
            continue
        if len(unit) > max_size:
            if current_parts:
                chunks.append(" ".join(current_parts))
                current_parts = []
                current_len = 0
            chunks.extend(_split_by_words(unit, max_size, overlap))
            continue

        added = len(unit) if not current_parts else len(unit) + 1
        if current_len + added <= max_size:
            current_parts.append(unit)
            current_len += added
        else:
            emitted = " ".join(current_parts)
            chunks.append(emitted)

            if overlap > 0:
                tail = _extract_overlap_tail(emitted, min(overlap, max_size - len(unit) - 1))
                if tail:
                    current_parts = [tail, unit]
                    current_len = len(tail) + 1 + len(unit)
                else:
                    current_parts = [unit]
                    current_len = len(unit)
            else:
                current_parts = [unit]
                current_len = len(unit)

    if current_parts:
        chunks.append(" ".join(current_parts))

    return chunks


def _split_long_clause(text: str, max_size: int, overlap: int) -> list[str]:
    """Split an exceptionally long clause at subclause, sentence, then word boundaries."""
    stripped = text.strip()
    if not stripped:
        return []
    if len(stripped) <= max_size:
        return [stripped]

    # Step 1: Try subclause boundaries (a), (b), (i), or newlines
    sub_parts = [p.strip() for p in _SUBCLAUSE_SPLIT_RE.split(stripped) if p.strip()]
    units: list[str] = []
    for part in sub_parts:
        if len(part) <= max_size:
            units.append(part)
        else:
            # Step 2: Split oversized subclause by sentences
            units.extend(_split_sentences_safe(part))

    return _pack_units_with_overlap(units, max_size, overlap)


def _extract_overlap_tail(text: str, max_overlap: int) -> str:
    """Extract a clean word-aligned tail up to max_overlap characters."""
    if max_overlap <= 0 or not text:
        return ""
    if len(text) <= max_overlap:
        return text.strip()

    words = text.split()
    selected: list[str] = []
    total_len = 0
    for word in reversed(words):
        added = len(word) if not selected else len(word) + 1
        if total_len + added > max_overlap:
            break
        selected.insert(0, word)
        total_len += added
    return " ".join(selected)


def _format_page_locator(
    metadata: DocumentMetadata,
    page_numbers: list[int],
    paragraph_start: int,
    paragraph_end: int,
    section_heading: str | None,
) -> str:
    """Build an accurate page or paragraph/section locator without inventing DOCX page numbers."""
    if metadata.has_reliable_pagination and page_numbers:
        label = "Page" if metadata.file_type == "pdf" else "Page Break"
        plural = "Pages" if metadata.file_type == "pdf" else "Page Breaks"
        if len(page_numbers) == 1:
            return f"{label} {page_numbers[0]}"
        return f"{plural} {page_numbers[0]}-{page_numbers[-1]}"

    para_ref = (
        f"Paragraph {paragraph_start}"
        if paragraph_start == paragraph_end
        else f"Paragraphs {paragraph_start}-{paragraph_end}"
    )
    if section_heading:
        return f"{section_heading} · {para_ref}"
    return para_ref


class LegalChunker:
    """Legal-aware chunker preserving clauses, headings, overlap, and provenance metadata."""

    def __init__(
        self,
        *,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> None:
        self.chunk_size = chunk_size if chunk_size is not None else settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap if chunk_overlap is not None else settings.CHUNK_OVERLAP

        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be greater than 0.")
        if self.chunk_overlap < 0:
            raise ValueError("chunk_overlap must be >= 0.")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size.")

    def chunk_document(
        self,
        document: PreprocessedDocument,
        *,
        document_id: str | None = None,
    ) -> list[DocumentChunk]:
        """Split a preprocessed legal document into metadata-rich chunks."""
        paragraphs = document.all_paragraphs
        if not paragraphs:
            return []

        doc_id = document_id or document.metadata.sha256[:16]
        chunks: list[DocumentChunk] = []

        # Build logical blocks so headings stay bound to the paragraphs they introduce
        buffer: list[PreprocessedParagraph] = []
        buffer_len = 0
        pending_overlap_text = ""

        def flush_buffer() -> str:
            nonlocal buffer, buffer_len, pending_overlap_text
            if not buffer:
                return ""
            chunk_text = self._compose_chunk_text(buffer, pending_overlap_text)
            raw_text = "\n\n".join(p.raw_text for p in buffer if p.raw_text)
            chunk = self._build_chunk(
                document.metadata,
                doc_id=doc_id,
                chunk_index=len(chunks),
                text=chunk_text,
                raw_text=raw_text,
                paragraphs=buffer,
            )
            chunks.append(chunk)
            emitted_tail = (
                _extract_overlap_tail("\n\n".join(p.cleaned_text for p in buffer), self.chunk_overlap)
                if self.chunk_overlap > 0
                else ""
            )
            buffer = []
            buffer_len = 0
            return emitted_tail

        idx = 0
        while idx < len(paragraphs):
            para = paragraphs[idx]
            para_len = len(para.cleaned_text)

            # Avoid orphaning a heading at the end of a chunk when the following paragraph doesn't fit
            has_body_in_buffer = any(not p.is_heading for p in buffer)
            if para.is_heading and idx + 1 < len(paragraphs):
                next_para = paragraphs[idx + 1]
                combined_pair_len = para_len + 2 + len(next_para.cleaned_text)
                overhead = (len(pending_overlap_text) + 2) if pending_overlap_text else 0
                projected = (
                    buffer_len + 2 + combined_pair_len
                    if buffer
                    else overhead + combined_pair_len
                )
                if buffer and has_body_in_buffer and (
                    projected > self.chunk_size or buffer[-1].section_heading != para.section_heading
                ):
                    is_section_change = buffer[-1].section_heading != para.section_heading
                    pending_overlap_text = flush_buffer()
                    # Avoid bleeding the previous legal section's text into a brand-new section
                    if is_section_change:
                        pending_overlap_text = ""

            # Check if single paragraph exceeds chunk_size
            if para_len > self.chunk_size:
                heading_prefix = ""
                source_paras = [para]
                if buffer:
                    if all(p.is_heading for p in buffer):
                        heading_prefix = "\n\n".join(p.cleaned_text for p in buffer)
                        source_paras = [*buffer, para]
                        buffer = []
                        buffer_len = 0
                    else:
                        pending_overlap_text = flush_buffer()

                text_to_split = (
                    f"{heading_prefix}\n\n{para.cleaned_text}"
                    if heading_prefix
                    else para.cleaned_text
                )
                raw_to_keep = "\n\n".join(p.raw_text for p in source_paras if p.raw_text)
                pieces = _split_long_clause(text_to_split, self.chunk_size, self.chunk_overlap)
                for piece_idx, piece in enumerate(pieces):
                    prefix = (
                        _extract_overlap_tail(pending_overlap_text, self.chunk_size - len(piece) - 2)
                        if piece_idx == 0 and pending_overlap_text and len(piece) + 2 < self.chunk_size
                        else ""
                    )
                    full_piece = f"{prefix}\n\n{piece}" if prefix else piece
                    if len(full_piece) > self.chunk_size:
                        full_piece = piece
                    chunks.append(
                        self._build_chunk(
                            document.metadata,
                            doc_id=doc_id,
                            chunk_index=len(chunks),
                            text=full_piece,
                            raw_text=raw_to_keep,
                            paragraphs=source_paras,
                        )
                    )
                    pending_overlap_text = (
                        _extract_overlap_tail(piece, self.chunk_overlap)
                        if self.chunk_overlap > 0
                        else ""
                    )
                idx += 1
                continue

            # Normal paragraph fitting
            overhead = (len(pending_overlap_text) + 2) if (not buffer and pending_overlap_text) else 0
            added_len = para_len if not buffer else para_len + 2
            if overhead + buffer_len + added_len <= self.chunk_size:
                buffer.append(para)
                buffer_len += added_len
                idx += 1
            else:
                if buffer:
                    pending_overlap_text = flush_buffer()
                else:
                    # Drop overlap if overlap + single paragraph exceeds chunk_size
                    pending_overlap_text = ""

        if buffer:
            flush_buffer()

        return chunks

    def _compose_chunk_text(
        self, paragraphs: list[PreprocessedParagraph], overlap_text: str
    ) -> str:
        body = "\n\n".join(p.cleaned_text for p in paragraphs)
        if not overlap_text:
            return body
        available = self.chunk_size - len(body) - 2
        if available <= 0:
            return body
        trimmed_overlap = _extract_overlap_tail(overlap_text, available)
        if not trimmed_overlap:
            return body
        return f"{trimmed_overlap}\n\n{body}"

    def _build_chunk(
        self,
        doc_meta: DocumentMetadata,
        *,
        doc_id: str,
        chunk_index: int,
        text: str,
        raw_text: str,
        paragraphs: list[PreprocessedParagraph],
    ) -> DocumentChunk:
        if doc_meta.has_reliable_pagination:
            page_numbers = sorted(
                {p.page_number for p in paragraphs if p.page_number is not None}
            )
            page_number = page_numbers[0] if page_numbers else None
        else:
            page_numbers = []
            page_number = None

        p_start = paragraphs[0].paragraph_index
        p_end = paragraphs[-1].paragraph_index

        headings = [p.section_heading for p in paragraphs if p.section_heading]
        section_heading = headings[0] if headings else None

        clauses: list[str] = []
        for p in paragraphs:
            cid = p.clause_number or extract_clause_number(p.cleaned_text)
            if cid and cid not in clauses:
                clauses.append(cid)

        page_locator = _format_page_locator(
            doc_meta,
            page_numbers,
            p_start,
            p_end,
            section_heading,
        )

        metadata = ChunkMetadata(
            document_id=doc_id,
            filename=doc_meta.filename,
            file_type=doc_meta.file_type,
            chunk_id=f"{doc_id}_chunk_{chunk_index:04d}",
            chunk_index=chunk_index,
            page_number=page_number,
            page_numbers=page_numbers,
            page_locator=page_locator,
            paragraph_start=p_start,
            paragraph_end=p_end,
            section_heading=section_heading,
            clause_numbers=clauses,
            char_count=len(text),
            word_count=len(text.split()),
        )
        return DocumentChunk(text=text, raw_text=raw_text, metadata=metadata)

    def chunk_documents(
        self,
        documents: list[PreprocessedDocument],
        *,
        document_ids: dict[str, str] | None = None,
    ) -> ChunkingResult:
        """Chunk multiple preprocessed documents into a single aggregated ChunkingResult."""
        result = ChunkingResult()
        id_map = document_ids or {}

        for doc in documents:
            doc_id = id_map.get(doc.metadata.filename) or id_map.get(doc.metadata.file_path)
            doc_chunks = self.chunk_document(doc, document_id=doc_id)
            resolved_id = (
                doc_chunks[0].metadata.document_id
                if doc_chunks
                else (doc_id or doc.metadata.sha256[:16])
            )
            result.chunks.extend(doc_chunks)
            result.document_chunk_counts[resolved_id] = len(doc_chunks)

        return result

    def chunk_text(
        self,
        text: str,
        *,
        filename: str = "inline.txt",
        document_id: str = "inline_doc",
    ) -> list[DocumentChunk]:
        """Convenience helper to clean and chunk raw text directly."""
        cleaned = normalize_whitespace(normalize_unicode(text))
        if not cleaned:
            return []

        raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", cleaned) if b.strip()]
        paragraphs = [
            PreprocessedParagraph(
                paragraph_index=idx,
                page_number=None,
                source_page_number=1,
                cleaned_text=block,
                raw_text=block,
                is_heading=False,
                clause_number=extract_clause_number(block),
                section_heading=None,
            )
            for idx, block in enumerate(raw_blocks, start=1)
        ]
        # Build lightweight synthetic PreprocessedDocument without requiring disk file
        from app.preprocessing.models import PreprocessedPage

        meta = DocumentMetadata(
            filename=filename,
            file_path=filename,
            file_type="txt",
            file_size_bytes=len(text.encode("utf-8")),
            sha256=document_id.ljust(16, "0"),
            total_pages=1,
            has_reliable_pagination=False,
            total_chars=len(cleaned),
            total_words=len(cleaned.split()),
        )
        synthetic = PreprocessedDocument(
            metadata=meta,
            pages=[
                PreprocessedPage(
                    page_number=None,
                    source_page_number=1,
                    raw_text=text,
                    cleaned_text=cleaned,
                    paragraphs=paragraphs,
                )
            ],
        )
        return self.chunk_document(synthetic, document_id=document_id)


def chunk_document(
    document: PreprocessedDocument,
    *,
    document_id: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[DocumentChunk]:
    """Convenience function to chunk a single preprocessed document."""
    return LegalChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap).chunk_document(
        document, document_id=document_id
    )


def chunk_documents(
    documents: list[PreprocessedDocument],
    *,
    document_ids: dict[str, str] | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> ChunkingResult:
    """Convenience function to chunk multiple preprocessed documents."""
    return LegalChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap).chunk_documents(
        documents, document_ids=document_ids
    )
