"""End-to-end RAG pipeline package."""

from app.pipeline.conversation_store import (
    ChatMessage,
    ConversationRecord,
    ConversationStoreProtocol,
    LocalConversationStore,
    contextualize_followup_query,
)
from app.pipeline.document_store import (
    DocumentStoreProtocol,
    LocalDocumentStore,
    LocalProcessingJobStore,
    ProcessingJobStoreProtocol,
)
from app.pipeline.exceptions import (
    ConversationNotFoundError,
    DocumentNotFoundPipelineError,
    PipelineError,
)
from app.pipeline.ingestion_pipeline import DocumentIngestionPipeline
from app.pipeline.models import DocumentRecord, IngestionPipelineResult, ProcessingJobRecord
from app.pipeline.rag_pipeline import RAGPipeline
from app.pipeline.retrieval_pipeline import RetrievalPipeline

__all__ = [
    "ChatMessage",
    "ConversationNotFoundError",
    "ConversationRecord",
    "ConversationStoreProtocol",
    "DocumentIngestionPipeline",
    "DocumentNotFoundPipelineError",
    "DocumentRecord",
    "DocumentStoreProtocol",
    "IngestionPipelineResult",
    "LocalConversationStore",
    "LocalDocumentStore",
    "LocalProcessingJobStore",
    "PipelineError",
    "ProcessingJobRecord",
    "ProcessingJobStoreProtocol",
    "RAGPipeline",
    "RetrievalPipeline",
    "contextualize_followup_query",
]
