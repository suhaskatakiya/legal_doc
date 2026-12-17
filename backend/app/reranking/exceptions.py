"""Custom exceptions for Cross-Encoder reranking with safe error messages."""


class RerankingError(Exception):
    """Base exception for reranking failures without leaking internal paths or traces."""


class RerankerModelLoadError(RerankingError):
    """Raised when the configured Cross-Encoder model cannot be loaded."""


class InvalidRerankerInputError(RerankingError):
    """Raised when reranker inputs (query, chunks, or parameters) are invalid."""


class InvalidRerankScoreError(RerankingError):
    """Raised when reranker predictions contain non-finite (NaN/Inf) or mismatched scores."""
