"""Central RAG Pipeline service connecting ingestion, retrieval, reranking, and generation."""

import uuid
from pathlib import Path

from typing import TYPE_CHECKING

from app.chunking import LegalChunker
from app.config import settings
from app.database.session import DatabaseManager
from app.embeddings import EmbeddingService
from app.generation import BaseLLMClient, GeneratedAnswerResponse, GenerationService
from app.ingestion import DocumentIngestor
from app.legal_analysis import (
    AnalysisStoreProtocol,
    ClauseExtractionResult,
    ClauseExtractor,
    ComparisonNotFoundError,
    ComparisonStoreProtocol,
    ContractComparator,
    ContractComparisonResult,
    DocumentAnalysisBundle,
    LocalAnalysisStore,
    LocalComparisonStore,
    RiskAnalysisResult,
    RiskAnalyzer,
)
from app.reports import (
    LocalReportStore,
    PDFReportGenerator,
    ReportNotFoundError,
    ReportRecord,
    ReportStoreProtocol,
)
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
)
from app.pipeline.ingestion_pipeline import DocumentIngestionPipeline
from app.pipeline.models import DocumentRecord, IngestionPipelineResult, ProcessingJobRecord
from app.pipeline.retrieval_pipeline import RetrievalPipeline
from app.preprocessing import TextPreprocessor
from app.reranking import BaseReranker, CrossEncoderReranker
from app.retrieval import (
    BM25Retriever,
    HybridRetriever,
    RetrievalAuthContext,
    RetrievalFilters,
    SemanticRetriever,
    resolve_authorized_user_id,
)
from app.security.guards import validate_identifier, validate_path_within
from app.vectorstore import QdrantVectorStore, VectorSearchResult

if TYPE_CHECKING:
    from app.database.user_store import SQLUserStore


class RAGPipeline:
    """Central facade orchestrating the complete Phase 1-10 legal document RAG workflow."""

    def __init__(
        self,
        *,
        db_manager: DatabaseManager | None = None,
        user_store: "SQLUserStore | None" = None,
        document_store: DocumentStoreProtocol | None = None,
        job_store: ProcessingJobStoreProtocol | None = None,
        conversation_store: ConversationStoreProtocol | None = None,
        analysis_store: AnalysisStoreProtocol | None = None,
        comparison_store: ComparisonStoreProtocol | None = None,
        report_store: ReportStoreProtocol | None = None,
        ingestor: DocumentIngestor | None = None,
        preprocessor: TextPreprocessor | None = None,
        chunker: LegalChunker | None = None,
        embedding_service: EmbeddingService | None = None,
        vector_store: QdrantVectorStore | None = None,
        bm25_retriever: BM25Retriever | None = None,
        reranker: BaseReranker | None = None,
        llm_client: BaseLLMClient | None = None,
    ) -> None:
        use_sql = db_manager is not None or (
            settings.PERSISTENCE_BACKEND == "sql"
            and not isinstance(document_store, LocalDocumentStore)
        )
        self._owns_db_manager = False
        if use_sql:
            from app.database.stores import (
                SQLAnalysisStore,
                SQLComparisonStore,
                SQLConversationStore,
                SQLDocumentStore,
                SQLProcessingJobStore,
                SQLReportStore,
            )
            from app.database.user_store import SQLUserStore

            if db_manager is None:
                self.db_manager: DatabaseManager | None = DatabaseManager(auto_create_tables=True)
                self._owns_db_manager = True
            else:
                self.db_manager = db_manager
            self.user_store: "SQLUserStore | None" = user_store or SQLUserStore(self.db_manager)
            self.document_store: DocumentStoreProtocol = document_store or SQLDocumentStore(
                self.db_manager
            )
            self.job_store: ProcessingJobStoreProtocol = job_store or SQLProcessingJobStore(
                self.db_manager
            )
            self.conversation_store: ConversationStoreProtocol = (
                conversation_store or SQLConversationStore(self.db_manager)
            )
            self.analysis_store: AnalysisStoreProtocol = analysis_store or SQLAnalysisStore(
                self.db_manager
            )
            self.comparison_store: ComparisonStoreProtocol = comparison_store or SQLComparisonStore(
                self.db_manager
            )
            self.report_store: ReportStoreProtocol = report_store or SQLReportStore(
                self.db_manager
            )
        else:
            self.db_manager = None
            self.user_store = user_store
            self.document_store = document_store or LocalDocumentStore()
            self.job_store = job_store or LocalProcessingJobStore()
            self.conversation_store = conversation_store or LocalConversationStore()
            self.analysis_store = analysis_store or LocalAnalysisStore()
            self.comparison_store = comparison_store or LocalComparisonStore()
            self.report_store = report_store or LocalReportStore()

        self.ingestor = ingestor or DocumentIngestor()
        self.preprocessor = preprocessor or TextPreprocessor()
        self.chunker = chunker or LegalChunker()
        self.embedding_service = embedding_service or EmbeddingService()
        self.vector_store = vector_store or QdrantVectorStore()
        self.bm25_retriever = bm25_retriever or BM25Retriever()
        self.reranker = (
            reranker
            if reranker is not None
            else CrossEncoderReranker(enabled=settings.RERANKER_ENABLED)
        )

        self.semantic_retriever = SemanticRetriever(self.vector_store, self.embedding_service)
        self.hybrid_retriever = HybridRetriever(
            self.semantic_retriever,
            self.bm25_retriever,
            reranker=self.reranker,
            rerank_enabled=self.reranker.enabled,
        )

        self.ingestion_pipeline = DocumentIngestionPipeline(
            document_store=self.document_store,
            job_store=self.job_store,
            ingestor=self.ingestor,
            preprocessor=self.preprocessor,
            chunker=self.chunker,
            embedding_service=self.embedding_service,
            vector_store=self.vector_store,
            bm25_retriever=self.bm25_retriever,
        )
        self.retrieval_pipeline = RetrievalPipeline(
            vector_store=self.vector_store,
            bm25_retriever=self.bm25_retriever,
            hybrid_retriever=self.hybrid_retriever,
        )
        self.generation_service = GenerationService(llm_client=llm_client)
        injected_llm = self.generation_service.llm_client if llm_client is not None else None
        self.clause_extractor = ClauseExtractor(llm_client=injected_llm)
        self.risk_analyzer = RiskAnalyzer(llm_client=injected_llm)
        self.contract_comparator = ContractComparator(llm_client=injected_llm)
        self.pdf_report_generator = PDFReportGenerator()

    def ingest_upload(
        self,
        filename: str,
        file_bytes: bytes,
        *,
        authorized_user: RetrievalAuthContext | str,
        replace_existing: bool = False,
    ) -> IngestionPipelineResult:
        """Ingest and index an uploaded file into Qdrant, BM25, and the document registry."""
        return self.ingestion_pipeline.ingest_upload(
            filename,
            file_bytes,
            authorized_user=authorized_user,
            replace_existing=replace_existing,
        )

    def ingest_file(
        self,
        file_path: str | Path,
        *,
        authorized_user: RetrievalAuthContext | str,
        replace_existing: bool = False,
    ) -> IngestionPipelineResult:
        """Ingest and index an existing local file path."""
        return self.ingestion_pipeline.ingest_file(
            file_path,
            authorized_user=authorized_user,
            replace_existing=replace_existing,
        )

    def list_documents(
        self, *, authorized_user: RetrievalAuthContext | str
    ) -> list[DocumentRecord]:
        """List all documents belonging strictly to authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        return self.document_store.list_records(user_id=user_id)

    def list_processing_jobs(
        self, *, authorized_user: RetrievalAuthContext | str
    ) -> list[ProcessingJobRecord]:
        """List ingestion processing jobs owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        return self.job_store.list_jobs(user_id=user_id)

    def get_processing_job(
        self, job_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> ProcessingJobRecord | None:
        """Fetch a processing job owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_job = validate_identifier(job_id, field_name="job_id")
        return self.job_store.get_job(safe_job, user_id=user_id)

    def get_document(
        self, document_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> DocumentRecord:
        """Fetch a single document owned by authorized_user or raise DocumentNotFoundPipelineError."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_doc = validate_identifier(document_id, field_name="document_id")
        record = self.document_store.get_record(safe_doc, user_id=user_id)
        if record is None:
            raise DocumentNotFoundPipelineError(f"Document '{safe_doc}' was not found.")
        return record

    def list_document_chunks(
        self, document_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> tuple[DocumentRecord, list[VectorSearchResult]]:
        """List ordered indexed chunks for a user-owned document (Document Viewer)."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        chunks = self.vector_store.list_document_chunks(record.document_id, user_id=user_id)
        return record, chunks

    def get_document_download(
        self, document_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> tuple[DocumentRecord, Path]:
        """Validate ownership and path containment and return (DocumentRecord, safe_file_path)."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        user_root = (self.document_store.upload_dir / user_id).resolve()
        safe_path = validate_path_within(Path(record.stored_path), allowed_root=user_root)
        if not safe_path.exists() or not safe_path.is_file():
            raise DocumentNotFoundPipelineError(
                f"Uploaded file for '{record.document_id}' is unavailable."
            )
        return record, safe_path

    def delete_document(
        self, document_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> int:
        """Delete a document owned by authorized_user across Qdrant, BM25, disk, registry, analyses, and reports."""
        user_id = resolve_authorized_user_id(authorized_user)
        deleted = self.ingestion_pipeline.delete_document(
            document_id, authorized_user=user_id
        )
        self.analysis_store.delete_bundle(document_id, user_id=user_id)
        self.report_store.delete_reports_for_document(document_id, user_id=user_id)
        return deleted

    def extract_document_clauses(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        force_refresh: bool = False,
    ) -> ClauseExtractionResult:
        """Extract and categorize legal clauses for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        if not force_refresh:
            existing = self.analysis_store.get_bundle(record.document_id, user_id=user_id)
            if existing and existing.clause_extraction is not None:
                return existing.clause_extraction

        chunks = self.vector_store.list_document_chunks(
            record.document_id, user_id=user_id
        )
        result = self.clause_extractor.extract_clauses(
            chunks, document_id=record.document_id, filename=record.filename
        )
        self.analysis_store.save_clause_extraction(
            user_id=user_id,
            document_id=record.document_id,
            filename=record.filename,
            result=result,
            create_new_version=force_refresh,
        )
        return result

    def analyze_document_risks(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        force_refresh: bool = False,
        include_clause_context: bool = True,
    ) -> RiskAnalysisResult:
        """Run Low/Medium/High legal risk screening for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        if not force_refresh:
            existing = self.analysis_store.get_bundle(record.document_id, user_id=user_id)
            if existing and existing.risk_analysis is not None:
                return existing.risk_analysis

        clause_result: ClauseExtractionResult | None = None
        if include_clause_context:
            existing_bundle = self.analysis_store.get_bundle(record.document_id, user_id=user_id)
            if existing_bundle and existing_bundle.clause_extraction is not None:
                clause_result = existing_bundle.clause_extraction
            else:
                clause_result = self.extract_document_clauses(
                    record.document_id, authorized_user=user_id, force_refresh=force_refresh
                )

        chunks = self.vector_store.list_document_chunks(
            record.document_id, user_id=user_id
        )
        result = self.risk_analyzer.analyze_risks(
            chunks,
            document_id=record.document_id,
            filename=record.filename,
            clause_extraction=clause_result,
        )
        self.analysis_store.save_risk_analysis(
            user_id=user_id,
            document_id=record.document_id,
            filename=record.filename,
            result=result,
        )
        return result

    def analyze_document(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        force_refresh: bool = False,
    ) -> DocumentAnalysisBundle:
        """Run combined clause extraction and risk analysis for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        clauses = self.extract_document_clauses(
            record.document_id, authorized_user=user_id, force_refresh=force_refresh
        )
        risks = self.analyze_document_risks(
            record.document_id,
            authorized_user=user_id,
            force_refresh=force_refresh,
            include_clause_context=True,
        )
        bundle = self.analysis_store.get_bundle(record.document_id, user_id=user_id)
        assert bundle is not None
        return bundle

    def get_document_analysis(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
    ) -> DocumentAnalysisBundle:
        """Fetch persisted clause extraction and risk analysis for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        bundle = self.analysis_store.get_bundle(record.document_id, user_id=user_id)
        if bundle is None:
            return DocumentAnalysisBundle(
                document_id=record.document_id,
                user_id=user_id,
                filename=record.filename,
            )
        return bundle

    def get_document_analysis_history(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
    ) -> tuple[DocumentRecord, list[DocumentAnalysisBundle]]:
        """List preserved historical analysis runs (newest first) for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        list_hist = getattr(self.analysis_store, "list_bundle_history", None)
        if callable(list_hist):
            return record, list_hist(record.document_id, user_id=user_id)
        latest = self.analysis_store.get_bundle(record.document_id, user_id=user_id)
        return record, ([latest] if latest is not None else [])

    def delete_document_analysis(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
    ) -> bool:
        """Delete stored analysis bundles for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)
        return self.analysis_store.delete_bundle(record.document_id, user_id=user_id)

    def compare_documents(
        self,
        document_a_id: str,
        document_b_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
    ) -> ContractComparisonResult:
        """Compare two user-owned documents side-by-side and persist the result."""
        user_id = resolve_authorized_user_id(authorized_user)
        doc_a = self.get_document(document_a_id, authorized_user=user_id)
        doc_b = self.get_document(document_b_id, authorized_user=user_id)

        chunks_a = self.vector_store.list_document_chunks(doc_a.document_id, user_id=user_id)
        chunks_b = self.vector_store.list_document_chunks(doc_b.document_id, user_id=user_id)

        result = self.contract_comparator.compare_contracts(
            chunks_a,
            chunks_b,
            user_id=user_id,
            document_a_id=doc_a.document_id,
            document_a_filename=doc_a.filename,
            document_b_id=doc_b.document_id,
            document_b_filename=doc_b.filename,
        )
        return self.comparison_store.save_comparison(result)

    def list_comparisons(
        self, *, authorized_user: RetrievalAuthContext | str
    ) -> list[ContractComparisonResult]:
        """List all contract comparisons owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        return self.comparison_store.list_comparisons(user_id=user_id)

    def get_comparison(
        self, comparison_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> ContractComparisonResult:
        """Fetch a saved comparison owned by authorized_user or raise ComparisonNotFoundError."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_cmp = validate_identifier(comparison_id, field_name="comparison_id")
        cmp = self.comparison_store.get_comparison(safe_cmp, user_id=user_id)
        if cmp is None:
            raise ComparisonNotFoundError(f"Comparison '{safe_cmp}' was not found.")
        return cmp

    def delete_comparison(
        self, comparison_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> bool:
        """Delete a comparison owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_cmp = validate_identifier(comparison_id, field_name="comparison_id")
        deleted = self.comparison_store.delete_comparison(safe_cmp, user_id=user_id)
        if not deleted:
            raise ComparisonNotFoundError(f"Comparison '{safe_cmp}' was not found.")
        return True

    def generate_pdf_report(
        self,
        document_id: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        include_clauses: bool = True,
        include_risks: bool = True,
        comparison_id: str | None = None,
        force_refresh_analysis: bool = False,
    ) -> ReportRecord:
        """Generate and store a downloadable PDF analysis report for a user-owned document."""
        user_id = resolve_authorized_user_id(authorized_user)
        record = self.get_document(document_id, authorized_user=user_id)

        clauses: ClauseExtractionResult | None = None
        if include_clauses:
            clauses = self.extract_document_clauses(
                record.document_id,
                authorized_user=user_id,
                force_refresh=force_refresh_analysis,
            )

        risks: RiskAnalysisResult | None = None
        if include_risks:
            risks = self.analyze_document_risks(
                record.document_id,
                authorized_user=user_id,
                force_refresh=force_refresh_analysis,
                include_clause_context=include_clauses,
            )

        comparison: ContractComparisonResult | None = None
        if comparison_id is not None:
            comparison = self.get_comparison(comparison_id, authorized_user=user_id)

        pdf_bytes = self.pdf_report_generator.generate_document_report_bytes(
            document=record,
            clause_extraction=clauses,
            risk_analysis=risks,
            comparison=comparison,
        )
        report_id = f"rep_{uuid.uuid4().hex[:16]}"
        stem = Path(record.filename).stem[:60] or "document"
        report_filename = f"legal_report_{stem}_{report_id}.pdf"

        return self.report_store.save_report_bytes(
            user_id=user_id,
            report_id=report_id,
            document_id=record.document_id,
            source_filename=record.filename,
            report_filename=report_filename,
            pdf_bytes=pdf_bytes,
            report_type="comparison" if comparison is not None else "document_analysis",
            comparison_id=comparison.comparison_id if comparison is not None else None,
        )

    def list_reports(
        self, *, authorized_user: RetrievalAuthContext | str
    ) -> list[ReportRecord]:
        """List all generated PDF reports owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        return self.report_store.list_reports(user_id=user_id)

    def get_report(
        self, report_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> ReportRecord:
        """Fetch metadata for a single report owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_rep = validate_identifier(report_id, field_name="report_id")
        rec = self.report_store.get_report(safe_rep, user_id=user_id)
        if rec is None:
            raise ReportNotFoundError(f"Report '{safe_rep}' was not found.")
        return rec

    def get_report_download(
        self, report_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> tuple[ReportRecord, Path]:
        """Validate ownership & path containment and return (ReportRecord, safe_pdf_path)."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_rep = validate_identifier(report_id, field_name="report_id")
        return self.report_store.get_download_path(safe_rep, user_id=user_id)

    def delete_report(
        self, report_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> bool:
        """Delete a PDF report owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_rep = validate_identifier(report_id, field_name="report_id")
        deleted = self.report_store.delete_report(safe_rep, user_id=user_id)
        if not deleted:
            raise ReportNotFoundError(f"Report '{safe_rep}' was not found.")
        return True

    def create_conversation(
        self,
        *,
        authorized_user: RetrievalAuthContext | str,
        title: str | None = None,
        document_ids: list[str] | None = None,
    ) -> ConversationRecord:
        """Create a user-scoped conversation, validating any pre-selected document IDs."""
        user_id = resolve_authorized_user_id(authorized_user)
        for doc_id in document_ids or []:
            self.get_document(doc_id, authorized_user=user_id)
        return self.conversation_store.create_conversation(
            user_id=user_id, title=title, document_ids=document_ids
        )

    def list_conversations(
        self, *, authorized_user: RetrievalAuthContext | str
    ) -> list[ConversationRecord]:
        """List all conversations belonging strictly to authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        return self.conversation_store.list_conversations(user_id=user_id)

    def get_conversation(
        self, conversation_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> ConversationRecord:
        """Fetch a conversation owned by authorized_user or raise ConversationNotFoundError."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        conv = self.conversation_store.get_conversation(safe_conv, user_id=user_id)
        if conv is None:
            raise ConversationNotFoundError(f"Conversation '{safe_conv}' was not found.")
        return conv

    def update_conversation_title(
        self, conversation_id: str, *, title: str, authorized_user: RetrievalAuthContext | str
    ) -> ConversationRecord:
        """Rename a conversation owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        conv = self.conversation_store.update_conversation_title(
            safe_conv, user_id=user_id, title=title
        )
        if conv is None:
            raise ConversationNotFoundError(f"Conversation '{safe_conv}' was not found.")
        return conv

    def delete_conversation(
        self, conversation_id: str, *, authorized_user: RetrievalAuthContext | str
    ) -> bool:
        """Delete a conversation owned by authorized_user."""
        user_id = resolve_authorized_user_id(authorized_user)
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        deleted = self.conversation_store.delete_conversation(safe_conv, user_id=user_id)
        if not deleted:
            raise ConversationNotFoundError(f"Conversation '{safe_conv}' was not found.")
        return True

    def ask_with_history(
        self,
        question: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        conversation_id: str | None = None,
        document_ids: list[str] | None = None,
        top_k: int | None = None,
        filters: RetrievalFilters | None = None,
        rerank: bool | None = None,
    ) -> tuple[GeneratedAnswerResponse, str | None, str | None]:
        """
        Run full RAG with optional conversation context and persistence.

        Returns (GeneratedAnswerResponse, conversation_id, assistant_message_id).
        """
        user_id = resolve_authorized_user_id(authorized_user)
        retrieval_query = question
        history_payload: list[dict[str, str]] | None = None
        effective_doc_ids = document_ids

        if conversation_id is not None:
            conv = self.get_conversation(conversation_id, authorized_user=user_id)
            if effective_doc_ids is None and conv.document_ids:
                effective_doc_ids = conv.document_ids
            retrieval_query = contextualize_followup_query(question, conv.messages)
            history_payload = [
                {"role": msg.role, "content": msg.content} for msg in conv.messages[-6:]
            ]

        evidence = self.retrieval_pipeline.retrieve(
            retrieval_query,
            authorized_user=authorized_user,
            document_ids=effective_doc_ids,
            top_k=top_k,
            filters=filters,
            rerank=rerank,
        )
        response = self.generation_service.generate_answer(
            question,
            evidence,
            conversation_history=history_payload,
        )

        message_id: str | None = None
        if conversation_id is not None:
            _, assistant_msg = self.conversation_store.append_turn(
                conversation_id,
                user_id=user_id,
                user_question=question,
                response=response,
                document_ids=effective_doc_ids,
            )
            message_id = assistant_msg.message_id

        return response, conversation_id, message_id

    def ask(
        self,
        question: str,
        *,
        authorized_user: RetrievalAuthContext | str,
        conversation_id: str | None = None,
        document_ids: list[str] | None = None,
        top_k: int | None = None,
        filters: RetrievalFilters | None = None,
        rerank: bool | None = None,
    ) -> GeneratedAnswerResponse:
        """Run full RAG: retrieve + rerank user evidence, then generate grounded answer."""
        response, _, _ = self.ask_with_history(
            question,
            authorized_user=authorized_user,
            conversation_id=conversation_id,
            document_ids=document_ids,
            top_k=top_k,
            filters=filters,
            rerank=rerank,
        )
        return response

    def close(self) -> None:
        """Release Qdrant storage locks and SQL engine connections cleanly on shutdown."""
        self.vector_store.close()
        if self._owns_db_manager and self.db_manager is not None:
            self.db_manager.dispose()
