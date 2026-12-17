"""Custom exceptions for semantic, BM25, and hybrid retrieval."""


class RetrievalError(Exception):
    """Base exception for retrieval pipeline failures."""


class EmptyQueryError(RetrievalError):
    """Raised when a search query is empty or whitespace-only."""


class RetrievalAuthorizationError(RetrievalError):
    """Raised when user authorization context is missing, unverified, or invalid."""


class InvalidRetrievalConfigError(RetrievalError):
    """Raised when retrieval or fusion parameters are invalid."""
