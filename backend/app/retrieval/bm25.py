"""BM25 keyword retrieval with per-user isolation and legal-aware tokenization."""

import logging
import re
import threading

from rank_bm25 import BM25Okapi

from app.chunking.models import DocumentChunk
from app.config import settings
from app.preprocessing.cleaner import normalize_unicode
from app.retrieval.exceptions import EmptyQueryError, RetrievalError
from app.retrieval.filters import (
    matches_metadata_filters,
    resolve_authorized_user_id,
    validate_retrieval_filters,
)
from app.retrieval.models import RetrievalAuthContext, RetrievalFilters, RetrievedChunk
from app.security.guards import SecretMaskingFilter, validate_identifier
from app.vectorstore.exceptions import VectorStoreError
from app.vectorstore.qdrant_store import QdrantVectorStore, make_point_id

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")


def tokenize_legal_text(text: str) -> list[str]:
    """
    Tokenize legal text preserving section/clause identifiers (e.g. '4.2', 'non-compete')
    while also indexing component sub-tokens for hyphenated and dotted terms.
    """
    normalized = normalize_unicode(text).lower()
    raw_tokens = _TOKEN_RE.findall(normalized)
    tokens: list[str] = []
    for tok in raw_tokens:
        tokens.append(tok)
        if "-" in tok or "." in tok or "_" in tok:
            sub_parts = [p for p in re.split(r"[._-]+", tok) if p]
            if len(sub_parts) > 1:
                tokens.extend(sub_parts)
    return tokens


class BM25Retriever:
    """User-isolated BM25 keyword retriever over DocumentChunk objects."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._user_chunks: dict[str, dict[str, DocumentChunk]] = {}

    def index_chunks(
        self,
        chunks: list[DocumentChunk],
        *,
        authorized_user: RetrievalAuthContext | str,
        replace_document: bool = True,
    ) -> int:
        """Index DocumentChunk objects strictly under authorized_user's isolated corpus."""
        user_id = resolve_authorized_user_id(authorized_user)
        if not chunks:
            return 0

        doc_ids_in_batch = {
            validate_identifier(chunk.metadata.document_id, field_name="document_id")
            for chunk in chunks
        }

        with self._lock:
            user_map = self._user_chunks.setdefault(user_id, {})
            if replace_document:
                to_remove = [
                    pid
                    for pid, existing in user_map.items()
                    if existing.metadata.document_id in doc_ids_in_batch
                ]
                for pid in to_remove:
                    del user_map[pid]

            for chunk in chunks:
                doc_id = validate_identifier(chunk.metadata.document_id, field_name="document_id")
                pid = make_point_id(user_id, doc_id, chunk.metadata.chunk_id)
                user_map[pid] = chunk

        logger.debug(
            "Indexed %d chunks in BM25 for user=%s docs=%s",
            len(chunks),
            user_id,
            sorted(doc_ids_in_batch),
        )
        return len(chunks)

    def remove_document(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
    ) -> int:
        """Remove all indexed chunks for document_id belonging to authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_doc = validate_identifier(document_id, field_name="document_id")

        with self._lock:
            user_map = self._user_chunks.get(user_id)
            if not user_map:
                return 0
            keys_to_delete = [
                pid for pid, chunk in user_map.items() if chunk.metadata.document_id == safe_doc
            ]
            for pid in keys_to_delete:
                del user_map[pid]
            return len(keys_to_delete)

    def clear_user_index(self, *, authorized_user: RetrievalAuthContext | str) -> None:
        """Clear all BM25-indexed chunks for authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        with self._lock:
            self._user_chunks.pop(user_id, None)

    def count_user_chunks(self, *, authorized_user: RetrievalAuthContext | str) -> int:
        """Return total BM25-indexed chunks for authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        with self._lock:
            return len(self._user_chunks.get(user_id, {}))

    def sync_from_vectorstore(
        self,
        vector_store: QdrantVectorStore,
        *,
        authorized_user: RetrievalAuthContext | str,
        limit: int = 10000,
    ) -> int:
        """Populate authorized_user's BM25 index directly from Qdrant storage."""
        user_id = resolve_authorized_user_id(authorized_user)
        try:
            records = vector_store.list_user_chunks(user_id=user_id, limit=limit)
        except VectorStoreError as exc:
            raise RetrievalError(f"Failed to sync BM25 index from vector store: {exc}") from exc

        from app.chunking.models import ChunkMetadata

        chunks: list[DocumentChunk] = []
        for rec in records:
            meta = ChunkMetadata(
                document_id=rec.document_id,
                filename=rec.filename,
                file_type=rec.file_type,  # type: ignore[arg-type]
                chunk_id=rec.chunk_id,
                chunk_index=rec.chunk_index,
                page_number=rec.page_number,
                page_numbers=rec.page_numbers,
                page_locator=rec.page_locator,
                paragraph_start=rec.paragraph_start,
                paragraph_end=rec.paragraph_end,
                section_heading=rec.section_heading,
                clause_numbers=rec.clause_numbers,
                char_count=len(rec.text),
                word_count=len(rec.text.split()),
            )
            chunks.append(DocumentChunk(text=rec.text, raw_text=rec.raw_text, metadata=meta))

        self.clear_user_index(authorized_user=user_id)
        return self.index_chunks(chunks, authorized_user=user_id, replace_document=False)

    def retrieve(
        self,
        query: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        top_k: int | None = None,
        filters: RetrievalFilters | None = None,
    ) -> list[RetrievedChunk]:
        """Search authorized_user's BM25 index with optional metadata filtering."""
        if not isinstance(query, str) or not query.strip():
            raise EmptyQueryError("Query must not be empty.")

        resolved_k = top_k if top_k is not None else settings.RETRIEVAL_TOP_K
        if resolved_k <= 0:
            raise ValueError("top_k must be greater than 0.")

        user_id = resolve_authorized_user_id(authorized_user)
        validated_filters = validate_retrieval_filters(filters)

        query_tokens = tokenize_legal_text(query)
        if not query_tokens:
            return []

        with self._lock:
            user_entries = list(self._user_chunks.get(user_id, {}).items())

        if not user_entries:
            return []

        filtered_entries: list[tuple[str, DocumentChunk]] = []
        for pid, chunk in user_entries:
            if matches_metadata_filters(
                item_user_id=user_id,
                item_document_id=chunk.metadata.document_id,
                item_filename=chunk.metadata.filename,
                item_file_type=chunk.metadata.file_type,
                item_page_numbers=chunk.metadata.page_numbers,
                item_section_heading=chunk.metadata.section_heading,
                authorized_user_id=user_id,
                filters=validated_filters,
            ):
                filtered_entries.append((pid, chunk))

        if not filtered_entries:
            return []

        tokenized_corpus = [tokenize_legal_text(chunk.text) for _, chunk in filtered_entries]
        if not any(tokenized_corpus):
            return []

        bm25 = BM25Okapi(tokenized_corpus)
        raw_scores = bm25.get_scores(query_tokens)
        query_token_set = set(query_tokens)

        scored_candidates: list[tuple[float, int, str, DocumentChunk]] = []
        for (pid, chunk), doc_tokens, raw_score in zip(
            filtered_entries, tokenized_corpus, raw_scores
        ):
            overlap = sum(1 for tok in doc_tokens if tok in query_token_set)
            if overlap == 0:
                continue
            # Ensure exact keyword matches on tiny 1-2 chunk corpora are not dropped if IDF <= 0
            effective_score = float(raw_score) if float(raw_score) > 0 else 1e-6 * overlap
            scored_candidates.append((effective_score, overlap, pid, chunk))

        scored_candidates.sort(
            key=lambda item: (-item[0], -item[1], item[3].metadata.chunk_index)
        )

        results: list[RetrievedChunk] = []
        for rank, (score_val, _, pid, chunk) in enumerate(scored_candidates[:resolved_k], start=1):
            payload = chunk.to_payload()
            payload["user_id"] = user_id
            results.append(
                RetrievedChunk(
                    point_id=pid,
                    chunk_id=chunk.metadata.chunk_id,
                    document_id=chunk.metadata.document_id,
                    user_id=user_id,
                    text=chunk.text,
                    raw_text=chunk.raw_text,
                    filename=chunk.metadata.filename,
                    file_type=chunk.metadata.file_type,
                    page_number=chunk.metadata.page_number,
                    page_numbers=chunk.metadata.page_numbers,
                    page_locator=chunk.metadata.page_locator,
                    paragraph_start=chunk.metadata.paragraph_start,
                    paragraph_end=chunk.metadata.paragraph_end,
                    section_heading=chunk.metadata.section_heading,
                    clause_numbers=chunk.metadata.clause_numbers,
                    chunk_index=chunk.metadata.chunk_index,
                    retrieval_method="bm25",
                    score=score_val,
                    bm25_score=score_val,
                    bm25_rank=rank,
                    is_untrusted_evidence=True,
                    metadata=payload,
                )
            )

        logger.debug("BM25 retrieval returned %d chunks for user=%s", len(results), user_id)
        return results
