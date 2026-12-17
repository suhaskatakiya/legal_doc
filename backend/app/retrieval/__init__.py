"""Retrieval package: Semantic (Qdrant), BM25 keyword, Hybrid RRF, and metadata filtering."""

from app.retrieval.bm25 import BM25Retriever, tokenize_legal_text
from app.retrieval.exceptions import (
    EmptyQueryError,
    InvalidRetrievalConfigError,
    RetrievalAuthorizationError,
    RetrievalError,
)
from app.retrieval.filters import (
    matches_metadata_filters,
    resolve_authorized_user_id,
    validate_retrieval_filters,
)
from app.retrieval.hybrid import HybridRetriever, reciprocal_rank_fusion
from app.retrieval.models import RetrievalAuthContext, RetrievalFilters, RetrievedChunk
from app.retrieval.semantic import SemanticRetriever

__all__ = [
    "BM25Retriever",
    "EmptyQueryError",
    "HybridRetriever",
    "InvalidRetrievalConfigError",
    "RetrievalAuthContext",
    "RetrievalAuthorizationError",
    "RetrievalError",
    "RetrievalFilters",
    "RetrievedChunk",
    "SemanticRetriever",
    "matches_metadata_filters",
    "reciprocal_rank_fusion",
    "resolve_authorized_user_id",
    "tokenize_legal_text",
    "validate_retrieval_filters",
]
