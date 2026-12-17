"""Semantic vector retrieval backed by EmbeddingService and QdrantVectorStore."""

import logging

from app.config import settings
from app.embeddings.embedder import EmbeddingService
from app.embeddings.exceptions import EmbeddingError
from app.retrieval.exceptions import EmptyQueryError, RetrievalError
from app.retrieval.filters import (
    matches_metadata_filters,
    resolve_authorized_user_id,
    validate_retrieval_filters,
)
from app.retrieval.models import RetrievalAuthContext, RetrievalFilters, RetrievedChunk
from app.security.guards import SecretMaskingFilter
from app.vectorstore.exceptions import VectorStoreError
from app.vectorstore.qdrant_store import QdrantVectorStore

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())


class SemanticRetriever:
    """Retrieves relevant legal document chunks via dense vector similarity in Qdrant."""

    def __init__(
        self,
        vector_store: QdrantVectorStore,
        embedding_service: EmbeddingService,
    ) -> None:
        self.vector_store = vector_store
        self.embedding_service = embedding_service

    def retrieve(
        self,
        query: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        top_k: int | None = None,
        filters: RetrievalFilters | None = None,
        score_threshold: float | None = None,
    ) -> list[RetrievedChunk]:
        """Embed query and retrieve top-k semantically similar chunks for authorized_user."""
        if not isinstance(query, str) or not query.strip():
            raise EmptyQueryError("Query must not be empty.")

        resolved_k = top_k if top_k is not None else settings.RETRIEVAL_TOP_K
        if resolved_k <= 0:
            raise ValueError("top_k must be greater than 0.")

        user_id = resolve_authorized_user_id(authorized_user)
        validated_filters = validate_retrieval_filters(filters)

        if not self.vector_store.collection_exists():
            return []

        try:
            query_vector = self.embedding_service.embed_query(query.strip())
            # Over-fetch when section_heading post-filter is active so top_k can still be filled
            has_heading_filter = bool(
                validated_filters and validated_filters.section_headings
            )
            fetch_k = max(resolved_k * 4, 25) if has_heading_filter else resolved_k

            hits = self.vector_store.search(
                query_vector,
                user_id=user_id,
                top_k=fetch_k,
                document_ids=validated_filters.document_ids if validated_filters else None,
                filenames=validated_filters.filenames if validated_filters else None,
                file_types=validated_filters.file_types if validated_filters else None,
                page_numbers=validated_filters.page_numbers if validated_filters else None,
                score_threshold=score_threshold,
            )
        except (EmbeddingError, VectorStoreError) as exc:
            raise RetrievalError(f"Semantic retrieval failed: {exc}") from exc

        results: list[RetrievedChunk] = []
        for hit in hits:
            if not matches_metadata_filters(
                item_user_id=hit.user_id,
                item_document_id=hit.document_id,
                item_filename=hit.filename,
                item_file_type=hit.file_type,
                item_page_numbers=hit.page_numbers,
                item_section_heading=hit.section_heading,
                authorized_user_id=user_id,
                filters=validated_filters,
            ):
                continue

            results.append(
                RetrievedChunk(
                    point_id=hit.point_id,
                    chunk_id=hit.chunk_id,
                    document_id=hit.document_id,
                    user_id=hit.user_id,
                    text=hit.text,
                    raw_text=hit.raw_text,
                    filename=hit.filename,
                    file_type=hit.file_type,
                    page_number=hit.page_number,
                    page_numbers=hit.page_numbers,
                    page_locator=hit.page_locator,
                    paragraph_start=hit.paragraph_start,
                    paragraph_end=hit.paragraph_end,
                    section_heading=hit.section_heading,
                    clause_numbers=hit.clause_numbers,
                    chunk_index=hit.chunk_index,
                    retrieval_method="semantic",
                    score=hit.score,
                    semantic_score=hit.score,
                    semantic_rank=len(results) + 1,
                    is_untrusted_evidence=True,
                    metadata=hit.metadata,
                )
            )
            if len(results) >= resolved_k:
                break

        logger.debug(
            "Semantic retrieval returned %d chunks for user=%s",
            len(results),
            user_id,
        )
        return results
