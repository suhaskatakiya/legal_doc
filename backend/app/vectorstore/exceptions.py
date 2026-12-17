"""Custom exceptions for Qdrant vector database operations."""


class VectorStoreError(Exception):
    """Base exception for vector database errors."""


class CollectionNotFoundError(VectorStoreError):
    """Raised when attempting to query or modify a missing Qdrant collection."""


class VectorDimensionMismatchError(VectorStoreError):
    """Raised when vector dimensions do not match the collection configuration."""


class DuplicateDocumentError(VectorStoreError):
    """Raised when inserting a document that already exists without replace_existing=True."""


class VectorStorageError(VectorStoreError):
    """Raised when Qdrant storage, connection, or serialization fails."""
