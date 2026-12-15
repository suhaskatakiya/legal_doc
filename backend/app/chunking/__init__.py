"""Legal-aware document chunking package."""

from app.chunking.chunker import LegalChunker, chunk_document, chunk_documents
from app.chunking.models import ChunkMetadata, ChunkingResult, DocumentChunk

__all__ = [
    "ChunkMetadata",
    "ChunkingResult",
    "DocumentChunk",
    "LegalChunker",
    "chunk_document",
    "chunk_documents",
]
