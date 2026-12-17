"""Pipeline-level exceptions for document management and end-to-end RAG orchestration."""


class PipelineError(Exception):
    """Base exception for end-to-end RAG pipeline orchestration."""


class DocumentNotFoundPipelineError(PipelineError):
    """Raised when a requested document does not exist for the authorized user."""


class ConversationNotFoundError(PipelineError):
    """Raised when a requested conversation does not exist for the authorized user."""
