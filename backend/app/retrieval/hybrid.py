"""Hybrid retrieval combining Semantic and BM25 search via Reciprocal Rank Fusion (RRF)."""

import logging
from typing import TYPE_CHECKING

from app.config import settings
from app.retrieval.bm25 import BM25Retriever

if TYPE_CHECKING:
    from app.reranking.reranker import BaseReranker
from app.retrieval.exceptions import EmptyQueryError, InvalidRetrievalConfigError
from app.retrieval.filters import resolve_authorized_user_id, validate_retrieval_filters
from app.retrieval.models import RetrievalAuthContext, RetrievalFilters, RetrievedChunk
from app.retrieval.semantic import SemanticRetriever
from app.security.guards import SecretMaskingFilter

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())


def reciprocal_rank_fusion(
    semantic_results: list[RetrievedChunk],
    bm25_results: list[RetrievedChunk],
    *,
    rrf_k: int = 60,
    semantic_weight: float = 1.0,
    bm25_weight: float = 1.0,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """
    Fuse semantic and BM25 ranked lists with Reciprocal Rank Fusion,
    deduplicating chunks and preserving component scores and ranks.
    """
    if rrf_k < 1:
        raise InvalidRetrievalConfigError("rrf_k must be >= 1.")
    if semantic_weight < 0 or bm25_weight < 0 or (semantic_weight + bm25_weight) <= 0:
        raise InvalidRetrievalConfigError(
            "semantic_weight and bm25_weight must be >= 0 with at least one > 0."
        )

    fused: dict[tuple[str, str, str], RetrievedChunk] = {}

    for rank, item in enumerate(semantic_results, start=1):
        key = (item.user_id, item.document_id, item.chunk_id)
        contribution = semantic_weight * (1.0 / (rrf_k + rank))
        fused[key] = item.model_copy(
            update={
                "retrieval_method": "hybrid",
                "semantic_score": item.semantic_score if item.semantic_score is not None else item.score,
                "semantic_rank": rank,
                "rrf_score": contribution,
                "score": contribution,
            }
        )

    for rank, item in enumerate(bm25_results, start=1):
        key = (item.user_id, item.document_id, item.chunk_id)
        contribution = bm25_weight * (1.0 / (rrf_k + rank))
        bm25_val = item.bm25_score if item.bm25_score is not None else item.score
        existing = fused.get(key)
        if existing is None:
            fused[key] = item.model_copy(
                update={
                    "retrieval_method": "hybrid",
                    "bm25_score": bm25_val,
                    "bm25_rank": rank,
                    "rrf_score": contribution,
                    "score": contribution,
                }
            )
        else:
            new_rrf = (existing.rrf_score or 0.0) + contribution
            fused[key] = existing.model_copy(
                update={
                    "bm25_score": bm25_val,
                    "bm25_rank": rank,
                    "rrf_score": new_rrf,
                    "score": new_rrf,
                }
            )

    ranked = list(fused.values())
    ranked.sort(
        key=lambda c: (
            -(c.rrf_score or 0.0),
            -(c.semantic_score if c.semantic_score is not None else -1.0),
            -(c.bm25_score if c.bm25_score is not None else -1.0),
            c.chunk_index,
        )
    )

    if top_k is not None:
        return ranked[:top_k]
    return ranked


class HybridRetriever:
    """Combines SemanticRetriever and BM25Retriever with RRF fusion and optional Cross-Encoder reranking."""

    def __init__(
        self,
        semantic_retriever: SemanticRetriever,
        bm25_retriever: BM25Retriever,
        *,
        rrf_k: int | None = None,
        semantic_weight: float | None = None,
        bm25_weight: float | None = None,
        semantic_top_k: int | None = None,
        bm25_top_k: int | None = None,
        reranker: "BaseReranker | None" = None,
        rerank_enabled: bool | None = None,
        rerank_candidate_top_k: int | None = None,
    ) -> None:
        self.semantic_retriever = semantic_retriever
        self.bm25_retriever = bm25_retriever
        self.rrf_k = rrf_k if rrf_k is not None else settings.RRF_K
        self.semantic_weight = (
            semantic_weight if semantic_weight is not None else settings.RRF_SEMANTIC_WEIGHT
        )
        self.bm25_weight = bm25_weight if bm25_weight is not None else settings.RRF_BM25_WEIGHT
        self.semantic_top_k = (
            semantic_top_k if semantic_top_k is not None else settings.RETRIEVAL_SEMANTIC_TOP_K
        )
        self.bm25_top_k = bm25_top_k if bm25_top_k is not None else settings.RETRIEVAL_BM25_TOP_K
        self.rerank_candidate_top_k = (
            rerank_candidate_top_k
            if rerank_candidate_top_k is not None
            else settings.RERANKER_CANDIDATE_TOP_K
        )

        if self.rrf_k < 1:
            raise InvalidRetrievalConfigError("rrf_k must be >= 1.")
        if self.semantic_weight < 0 or self.bm25_weight < 0 or (self.semantic_weight + self.bm25_weight) <= 0:
            raise InvalidRetrievalConfigError(
                "semantic_weight and bm25_weight must be >= 0 with at least one > 0."
            )
        if self.semantic_top_k <= 0 or self.bm25_top_k <= 0:
            raise InvalidRetrievalConfigError("semantic_top_k and bm25_top_k must be > 0.")
        if self.rerank_candidate_top_k <= 0:
            raise InvalidRetrievalConfigError("rerank_candidate_top_k must be > 0.")

        self.reranker: "BaseReranker | None" = reranker
        if rerank_enabled is True and self.reranker is None:
            from app.reranking.reranker import CrossEncoderReranker

            self.reranker = CrossEncoderReranker(enabled=settings.RERANKER_ENABLED)

        if rerank_enabled is not None:
            self.rerank_enabled = bool(rerank_enabled)
        elif self.reranker is not None:
            self.rerank_enabled = bool(self.reranker.enabled)
        else:
            self.rerank_enabled = False

    def retrieve(
        self,
        query: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        top_k: int | None = None,
        filters: RetrievalFilters | None = None,
        semantic_top_k: int | None = None,
        bm25_top_k: int | None = None,
        rrf_k: int | None = None,
        semantic_weight: float | None = None,
        bm25_weight: float | None = None,
        rerank: bool | None = None,
        rerank_candidate_top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """Execute semantic + BM25 search, RRF fusion, and optional Cross-Encoder reranking."""
        if not isinstance(query, str) or not query.strip():
            raise EmptyQueryError("Query must not be empty.")

        resolved_top_k = top_k if top_k is not None else settings.RETRIEVAL_TOP_K
        if resolved_top_k <= 0:
            raise ValueError("top_k must be greater than 0.")

        user_id = resolve_authorized_user_id(authorized_user)
        validated_filters = validate_retrieval_filters(filters)

        use_reranker = self.rerank_enabled if rerank is None else bool(rerank)
        active_reranker = self.reranker
        if use_reranker and active_reranker is None:
            from app.reranking.reranker import CrossEncoderReranker

            active_reranker = CrossEncoderReranker(enabled=settings.RERANKER_ENABLED)
            self.reranker = active_reranker

        should_rerank = bool(
            use_reranker and active_reranker is not None and active_reranker.enabled
        )

        candidate_k = resolved_top_k
        if should_rerank:
            cand_limit = (
                rerank_candidate_top_k
                if rerank_candidate_top_k is not None
                else self.rerank_candidate_top_k
            )
            if cand_limit <= 0:
                raise InvalidRetrievalConfigError("rerank_candidate_top_k must be > 0.")
            candidate_k = max(cand_limit, resolved_top_k)

        s_k = semantic_top_k if semantic_top_k is not None else max(self.semantic_top_k, candidate_k)
        b_k = bm25_top_k if bm25_top_k is not None else max(self.bm25_top_k, candidate_k)

        semantic_hits = self.semantic_retriever.retrieve(
            query,
            authorized_user=user_id,
            top_k=s_k,
            filters=validated_filters,
        )
        bm25_hits = self.bm25_retriever.retrieve(
            query,
            authorized_user=user_id,
            top_k=b_k,
            filters=validated_filters,
        )

        fused = reciprocal_rank_fusion(
            semantic_hits,
            bm25_hits,
            rrf_k=rrf_k if rrf_k is not None else self.rrf_k,
            semantic_weight=semantic_weight if semantic_weight is not None else self.semantic_weight,
            bm25_weight=bm25_weight if bm25_weight is not None else self.bm25_weight,
            top_k=candidate_k,
        )

        if should_rerank and fused and active_reranker is not None:
            final_results = active_reranker.rerank(
                query,
                fused,
                top_n=resolved_top_k,
                authorized_user=user_id,
            )
        else:
            final_results = fused[:resolved_top_k]

        logger.debug(
            "Hybrid retrieval returned %d chunks (semantic=%d, bm25=%d, reranked=%s) for user=%s",
            len(final_results),
            len(semantic_hits),
            len(bm25_hits),
            should_rerank,
            user_id,
        )
        return final_results
