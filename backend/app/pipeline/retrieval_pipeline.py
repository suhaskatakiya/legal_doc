"""End-to-end retrieval pipeline connecting Qdrant, BM25 sync, RRF, and Cross-Encoder reranking."""

import logging

from app.retrieval import (
    BM25Retriever,
    HybridRetriever,
    RetrievalAuthContext,
    RetrievalFilters,
    RetrievedChunk,
    resolve_authorized_user_id,
)
from app.security.guards import SecretMaskingFilter
from app.vectorstore import QdrantVectorStore

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())


class RetrievalPipeline:
    """Coordinates user-isolated hybrid retrieval, BM25 restart sync, and reranking."""

    def __init__(
        self,
        *,
        vector_store: QdrantVectorStore,
        bm25_retriever: BM25Retriever,
        hybrid_retriever: HybridRetriever,
    ) -> None:
        self.vector_store = vector_store
        self.bm25_retriever = bm25_retriever
        self.hybrid_retriever = hybrid_retriever

    def ensure_bm25_synced(self, *, authorized_user: RetrievalAuthContext | str) -> int:
        """Rebuild a user's BM25 index from Qdrant if empty after an application restart."""
        user_id = resolve_authorized_user_id(authorized_user)
        if (
            self.bm25_retriever.count_user_chunks(authorized_user=user_id) == 0
            and self.vector_store.collection_exists()
        ):
            synced = self.bm25_retriever.sync_from_vectorstore(
                self.vector_store, authorized_user=user_id
            )
            if synced > 0:
                logger.info("Synchronized %d chunks into BM25 from Qdrant for user=%s", synced, user_id)
            return synced
        return 0

    def retrieve(
        self,
        question: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        document_ids: list[str] | None = None,
        top_k: int | None = None,
        filters: RetrievalFilters | None = None,
        rerank: bool | None = None,
    ) -> list[RetrievedChunk]:
        """Run semantic + BM25 + RRF + Cross-Encoder reranking strictly scoped to authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        self.ensure_bm25_synced(authorized_user=user_id)

        effective_filters = filters
        if document_ids is not None:
            if filters is None:
                effective_filters = RetrievalFilters(document_ids=document_ids)
            else:
                effective_filters = filters.model_copy(update={"document_ids": document_ids})

        return self.hybrid_retriever.retrieve(
            question,
            authorized_user=authorized_user,
            top_k=top_k,
            filters=effective_filters,
            rerank=rerank,
        )
