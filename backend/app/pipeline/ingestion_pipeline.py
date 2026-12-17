"""End-to-end document ingestion and indexing pipeline."""

import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.chunking import LegalChunker
from app.config import settings
from app.embeddings import EmbeddingService
from app.ingestion import (
    DocumentIngestor,
    EmptyDocumentError,
    FileValidationError,
    UnsupportedFileTypeError,
    validate_file,
)
from app.pipeline.document_store import (
    DocumentStoreProtocol,
    LocalProcessingJobStore,
    ProcessingJobStoreProtocol,
)
from app.pipeline.exceptions import DocumentNotFoundPipelineError
from app.pipeline.models import DocumentRecord, IngestionPipelineResult, ProcessingJobRecord
from app.preprocessing import TextPreprocessor
from app.retrieval import BM25Retriever, RetrievalAuthContext, resolve_authorized_user_id
from app.security.guards import SecretMaskingFilter, sanitize_filename, validate_identifier
from app.vectorstore import DuplicateDocumentError, QdrantVectorStore

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())


class DocumentIngestionPipeline:
    """Orchestrates validation, extraction, preprocessing, chunking, embedding, and indexing."""

    def __init__(
        self,
        *,
        document_store: DocumentStoreProtocol,
        job_store: ProcessingJobStoreProtocol | None = None,
        ingestor: DocumentIngestor,
        preprocessor: TextPreprocessor,
        chunker: LegalChunker,
        embedding_service: EmbeddingService,
        vector_store: QdrantVectorStore,
        bm25_retriever: BM25Retriever,
    ) -> None:
        self.document_store = document_store
        self.job_store: ProcessingJobStoreProtocol = job_store or LocalProcessingJobStore()
        self.ingestor = ingestor
        self.preprocessor = preprocessor
        self.chunker = chunker
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_retriever = bm25_retriever

    def ingest_upload(
        self,
        filename: str,
        file_bytes: bytes,
        *,
        authorized_user: RetrievalAuthContext | str,
        replace_existing: bool = False,
    ) -> IngestionPipelineResult:
        """Validate uploaded bytes, persist safely under user directory, and index."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_name = sanitize_filename(filename)

        ext = Path(safe_name).suffix.lower()
        allowed = tuple(e.lower() for e in settings.ALLOWED_EXTENSIONS)
        if ext not in allowed:
            raise UnsupportedFileTypeError(
                f"Unsupported file type '{ext or 'none'}'. Allowed types: {', '.join(allowed)}"
            )
        if not file_bytes:
            raise FileValidationError(f"Uploaded file '{safe_name}' is empty (0 bytes).")
        if len(file_bytes) > settings.max_file_size_bytes:
            raise FileValidationError(
                f"Uploaded file '{safe_name}' exceeds maximum size of {settings.MAX_FILE_SIZE_MB} MB."
            )

        staging_path = self.document_store.allocate_upload_path(
            user_id, safe_name, prefix=f"staging_{uuid.uuid4().hex[:8]}"
        )
        staging_path.write_bytes(file_bytes)
        job = self.job_store.create_job(user_id=user_id, filename=safe_name)

        try:
            res = self._ingest_validated_source(
                source_path=staging_path,
                display_filename=safe_name,
                user_id=user_id,
                replace_existing=replace_existing,
                move_to_managed_storage=True,
                job_id=job.job_id,
            )
            self.job_store.update_job(
                job.job_id,
                user_id=user_id,
                status="completed",
                stage="completed",
                progress_percent=100,
                document_id=res.document.document_id,
            )
            return res
        except Exception as exc:
            self.document_store.remove_file_safely(staging_path)
            try:
                self.job_store.update_job(
                    job.job_id,
                    user_id=user_id,
                    status="failed",
                    stage="failed",
                    error_message=str(exc),
                )
            except Exception:
                pass
            raise

    def ingest_file(
        self,
        file_path: str | Path,
        *,
        authorized_user: RetrievalAuthContext | str,
        replace_existing: bool = False,
    ) -> IngestionPipelineResult:
        """Ingest an existing file path (copying it into managed user storage) and index."""
        user_id = resolve_authorized_user_id(authorized_user)
        validated = validate_file(file_path)
        safe_name = sanitize_filename(validated.filename)

        staging_path = self.document_store.allocate_upload_path(
            user_id, safe_name, prefix=f"staging_{uuid.uuid4().hex[:8]}"
        )
        shutil.copy2(validated.path, staging_path)
        job = self.job_store.create_job(user_id=user_id, filename=safe_name)

        try:
            res = self._ingest_validated_source(
                source_path=staging_path,
                display_filename=safe_name,
                user_id=user_id,
                replace_existing=replace_existing,
                move_to_managed_storage=True,
                job_id=job.job_id,
            )
            self.job_store.update_job(
                job.job_id,
                user_id=user_id,
                status="completed",
                stage="completed",
                progress_percent=100,
                document_id=res.document.document_id,
            )
            return res
        except Exception as exc:
            self.document_store.remove_file_safely(staging_path)
            try:
                self.job_store.update_job(
                    job.job_id,
                    user_id=user_id,
                    status="failed",
                    stage="failed",
                    error_message=str(exc),
                )
            except Exception:
                pass
            raise

    def _ingest_validated_source(
        self,
        *,
        source_path: Path,
        display_filename: str,
        user_id: str,
        replace_existing: bool,
        move_to_managed_storage: bool,
        job_id: str | None = None,
    ) -> IngestionPipelineResult:
        if job_id:
            self.job_store.update_job(job_id, user_id=user_id, stage="extracting", progress_percent=25)
        ingested = self.ingestor.ingest(source_path)
        document_id = ingested.metadata.sha256[:16]

        existing_record = self.document_store.get_record(document_id, user_id=user_id)
        existing_vectors = self.vector_store.get_document_chunk_count(document_id, user_id=user_id)
        is_duplicate = existing_record is not None or existing_vectors > 0

        if is_duplicate and not replace_existing:
            raise DuplicateDocumentError(
                f"Document '{display_filename}' (id={document_id}) already exists for this user."
            )

        preprocessed = self.preprocessor.preprocess(ingested)
        chunks = self.chunker.chunk_document(preprocessed, document_id=document_id)
        if not chunks:
            if ingested.metadata.is_scanned_pdf:
                raise EmptyDocumentError(
                    f"'{display_filename}' appears to be a scanned PDF with no extractable text; OCR is required."
                )
            raise EmptyDocumentError(
                f"'{display_filename}' produced no usable text chunks."
            )

        # Ensure chunks carry the sanitized user-facing display filename rather than staging prefix
        normalized_chunks = [
            chunk.model_copy(
                update={
                    "metadata": chunk.metadata.model_copy(update={"filename": display_filename})
                }
            )
            for chunk in chunks
        ]

        embeddings = self.embedding_service.embed_chunks(normalized_chunks)

        final_path = source_path
        if move_to_managed_storage:
            final_path = self.document_store.allocate_upload_path(
                user_id, display_filename, prefix=document_id
            )
            source_path.replace(final_path)

        upserted_to_qdrant = False
        try:
            upsert_res = self.vector_store.upsert_chunks(
                normalized_chunks,
                embeddings,
                user_id=user_id,
                replace_existing=replace_existing,
            )
            upserted_to_qdrant = True
            self.bm25_retriever.index_chunks(
                normalized_chunks,
                authorized_user=user_id,
                replace_document=True,
            )
        except Exception:
            if upserted_to_qdrant:
                try:
                    self.vector_store.delete_document(document_id, user_id=user_id)
                except Exception:
                    pass
            if move_to_managed_storage and not is_duplicate:
                self.document_store.remove_file_safely(final_path)
            raise

        now = datetime.now(timezone.utc)
        record = DocumentRecord(
            document_id=document_id,
            user_id=user_id,
            filename=display_filename,
            stored_path=str(final_path),
            file_type=ingested.metadata.file_type,
            file_size_bytes=ingested.metadata.file_size_bytes,
            sha256=ingested.metadata.sha256,
            total_pages=ingested.metadata.total_pages,
            has_reliable_pagination=ingested.metadata.has_reliable_pagination,
            total_chunks=len(normalized_chunks),
            is_scanned_pdf=ingested.metadata.is_scanned_pdf,
            ocr_required=ingested.metadata.ocr_required,
            status="indexed",
            source_metadata=ingested.metadata.source_metadata,
            created_at=existing_record.created_at if existing_record else now,
            updated_at=now,
        )
        self.document_store.save_record(record)

        logger.info(
            "Indexed document_id=%s (type=%s, chunks=%d) for user=%s",
            document_id,
            record.file_type,
            len(normalized_chunks),
            user_id,
        )
        return IngestionPipelineResult(
            document=record,
            chunks_indexed=upsert_res.points_upserted,
            replaced_existing=upsert_res.replaced_existing or is_duplicate,
            job_id=job_id,
        )

    def delete_document(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
    ) -> int:
        """Delete a user's document from Qdrant, BM25, local disk, and metadata registry."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_doc = validate_identifier(document_id, field_name="document_id")

        record = self.document_store.get_record(safe_doc, user_id=user_id)
        vector_count = self.vector_store.get_document_chunk_count(safe_doc, user_id=user_id)
        if record is None and vector_count == 0:
            raise DocumentNotFoundPipelineError(f"Document '{safe_doc}' was not found.")

        vectors_deleted = 0
        if self.vector_store.collection_exists():
            vectors_deleted = self.vector_store.delete_document(safe_doc, user_id=user_id)

        self.bm25_retriever.remove_document(safe_doc, authorized_user=user_id)

        if record is not None:
            self.document_store.remove_file_safely(record.stored_path)
            self.document_store.delete_record(safe_doc, user_id=user_id)

        logger.info(
            "Deleted document_id=%s (vectors=%d) for user=%s",
            safe_doc,
            vectors_deleted,
            user_id,
        )
        return vectors_deleted
