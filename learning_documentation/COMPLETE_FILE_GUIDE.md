# Complete File Guide

This guide catalogs the actual files, responsibilities, key symbols, inputs/outputs, and callers across the **AI Legal Document Analyzer** codebase. Every symbol listed here was directly verified in source files.

---

## 1. Root & Infrastructure Files

| Path | Purpose | Key Details |
|---|---|---|
| [docker-compose.yml](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/docker-compose.yml) | Multi-container deployment spec | Defines `postgres` (`postgres:16-alpine`), `qdrant` (`qdrant/qdrant:v1.13.2`), `backend`, and `frontend` with healthchecks and named volumes (`postgres_data`, `qdrant_storage`, `legal_uploads`, `legal_reports`). *Not executed locally (no Docker Engine).* |
| [.dockerignore](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/.dockerignore) | Build context exclusions | Excludes `.venv`, `.env`, `node_modules`, test caches, and local `data/` from Docker image builds. |
| [backend/Dockerfile](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/Dockerfile) | Backend container image | `python:3.13-slim`, installs `requirements.txt`, creates non-root `appuser`, runs `alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000`. |
| [frontend/Dockerfile](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/Dockerfile) | Multi-stage Frontend image | `node:22-alpine` builds `dist/` via `npm run build`, copies static assets into `nginx:1.27-alpine`. |
| [frontend/nginx.conf](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/nginx.conf) | Static SPA + reverse proxy | Serves `/usr/share/nginx/html`, enforces CSP/security headers, proxies `/api/` and `/health` to `http://backend:8000`. |
| [README.md](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/README.md) | Developer setup manual | Environment variables, local commands, Phase 1–20 overview. |
| [docs/SECURITY.md](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/docs/SECURITY.md) | Security architecture log | Documents implemented protections, pip-audit notes, and `sessionStorage` JWT trade-offs. |
| [backend/.env.example](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/.env.example) | Configuration template | Lists safe defaults and empty placeholders for `GEMINI_API_KEY`, `JWT_SECRET_KEY`, `DATABASE_URL`, and rate limits. |
| [backend/requirements.txt](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/requirements.txt) | Backend Python dependencies | FastAPI, Uvicorn, Pydantic, PyMuPDF, `python-docx`, `sentence-transformers`, `qdrant-client`, `rank-bm25`, `google-genai`, `reportlab`, SQLAlchemy, Alembic, `bcrypt`, `PyJWT`, `slowapi`. |
| [sample_documents/](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/sample_documents) | Sample test contracts | `employment.pdf`, `nda.docx`, `service_agreement.txt`. |

---

## 2. Backend Core (`backend/app/`)

| File Path | Responsibility | Important Classes / Functions | Calls / Called By |
|---|---|---|---|
| `backend/app/config.py` | Central settings loaded from `.env` + security validation | `Settings`, `validate_runtime_security()`, `get_settings()`, `resolve_path()` | Called by nearly every backend module; validated at app startup and auth checks. |
| `backend/app/main.py` | FastAPI app factory, lifespan, middleware, routers | `lifespan()`, `create_app()`, `add_security_headers()`, `home()`, `health_check()` | Mounts routers from `app.api.routes`, `SlowAPIMiddleware`, CORS, and `register_exception_handlers()`. |
| `backend/app/api/dependencies.py` | Request-scoped DI providers | `get_rag_pipeline()`, `get_auth_service()`, `get_current_user_context()`, `get_current_user_profile()` | Called via `Depends(...)` in all route files; delegates JWT decoding to `AuthService`. |
| `backend/app/api/errors.py` | Domain exception -> sanitized HTTP JSON mapping | `register_exception_handlers()`, `_safe_user_detail()`, `_json_error()` | Registered in `create_app()`; strips Windows/POSIX paths and calls `redact_secrets()`. |

### API Routes (`backend/app/api/routes/`) & Schemas (`backend/app/schemas/`)

| File Path | Responsibility | Key Endpoints / Schemas | Delegates To |
|---|---|---|---|
| `routes/auth.py` & `schemas/auth.py` | Registration, login, profile, password rotation | `POST /register` (201), `POST /login`, `GET /me`, `PATCH /me`, `POST /change-password` | `AuthService`, `@limiter.limit(auth_rate_limit)`. |
| `routes/documents.py` & `schemas/documents.py` | Upload, job tracking, listing, viewer chunks, safe download, delete | `POST /upload` (201), `GET /jobs`, `GET /jobs/{job_id}`, `GET ""`, `GET /{id}`, `GET /{id}/chunks`, `GET /{id}/download`, `DELETE /{id}` | `RAGPipeline`, `FileResponse`, `@limiter.limit(upload_rate_limit)`. |
| `routes/chat.py` & `schemas/chat.py` | Multi-turn conversations and grounded Q&A | `POST /conversations`, `GET /conversations`, `GET /conversations/{id}`, `PATCH`, `DELETE`, `POST /ask` | `RAGPipeline.ask_with_history()` and `ConversationStore`. |
| `routes/analysis.py` & `schemas/analysis.py` | Clause extraction and risk screening endpoints | `POST /{id}/clauses`, `POST /{id}/risks`, `POST /{id}/run`, `GET /{id}`, `GET /{id}/history`, `DELETE /{id}` | `RAGPipeline` -> `ClauseExtractor`, `RiskAnalyzer`, `AnalysisStore`. |
| `routes/comparisons.py` & `schemas/comparisons.py` | Two-contract side-by-side comparison endpoints | `POST /compare` (201), `GET ""`, `GET /{id}`, `DELETE /{id}` | `RAGPipeline` -> `ContractComparator`, `ComparisonStore`. |
| `routes/reports.py` & `schemas/reports.py` | PDF generation, listing, safe download, deletion | `POST /generate/{doc_id}` (201), `GET ""`, `GET /{id}`, `GET /{id}/download`, `DELETE /{id}` | `RAGPipeline` -> `PDFReportGenerator`, `ReportStore`. |

---

## 3. Document Ingestion, Preprocessing & Chunking

| File Path | Responsibility | Important Classes / Functions | Inputs -> Outputs |
|---|---|---|---|
| `app/ingestion/validator.py` | File existence, size, extension & binary header checks | `ValidatedFile`, `validate_file()`, `compute_sha256()`, `_validate_file_signature()` | File path -> `ValidatedFile` (raises `UnsupportedFileTypeError`, `FileValidationError`, `CorruptedDocumentError`). |
| `app/ingestion/extractor.py` | Native PDF, DOCX, TXT extraction + OCR hook trigger | `DocumentIngestor`, `_extract_pdf()`, `_extract_docx()`, `_extract_txt()`, `_paragraph_has_page_break()` | `ValidatedFile` -> `IngestedDocument` with `ExtractedPage[]`, `DocumentMetadata`, `has_reliable_pagination`. |
| `app/ingestion/ocr.py` | Pluggable OCR extension interface | `OCRProvider` (Protocol), `NoOpOCRProvider` | PNG bytes + page number -> text string (placeholder for future OCR). |
| `app/ingestion/models.py` & `exceptions.py` | Ingestion DTOs and exceptions | `IngestedDocument`, `ExtractedPage`, `DocumentMetadata`, `IngestionError` hierarchy | Used by `extractor.py` and `preprocessing/cleaner.py`. |
| `app/preprocessing/cleaner.py` & `models.py` | Non-destructive text cleaning preserving legal structure | `TextPreprocessor`, `normalize_unicode()`, `normalize_whitespace()`, `extract_clause_number()`, `is_heading_line()`, `_reconstruct_paragraphs()` | `IngestedDocument` -> `PreprocessedDocument` holding both `cleaned_text` and original `raw_text`. |
| `app/chunking/chunker.py` & `models.py` | Legal-aware splitting with overlap & provenance | `LegalChunker`, `_split_sentences_safe()`, `_split_long_clause()`, `_pack_units_with_overlap()`, `_format_page_locator()` | `PreprocessedDocument` -> `ChunkingResult` containing `DocumentChunk[]` with `ChunkMetadata`. |

---

## 4. Embeddings, Vector Store, Retrieval & Reranking

| File Path | Responsibility | Important Classes / Functions | Calls / Called By |
|---|---|---|---|
| `app/embeddings/embedder.py` & `exceptions.py` | Thread-safe SentenceTransformer loading, batching, finiteness checks | `EmbeddingService`, `get_sentence_transformer()`, `embed_texts()`, `embed_query()`, `embed_chunks()` | Called by `DocumentIngestionPipeline` and `SemanticRetriever`. |
| `app/vectorstore/qdrant_store.py`, `models.py`, `exceptions.py` | Qdrant local/server management, deterministic UUIDv5 points, user-filtered search | `QdrantVectorStore`, `make_point_id()`, `ensure_collection()`, `_build_user_filter()`, `upsert_chunks()`, `search()`, `list_document_chunks()`, `list_user_chunks()`, `delete_document()` | Called by `IngestionPipeline`, `SemanticRetriever`, `BM25Retriever.sync_from_vectorstore()`, and `RAGPipeline`. |
| `app/retrieval/filters.py` | Mandatory server-verified identity check + metadata predicates | `resolve_authorized_user_id()`, `validate_retrieval_filters()`, `matches_metadata_filters()` | Called by `SemanticRetriever`, `BM25Retriever`, `HybridRetriever`, `CrossEncoderReranker`, and `RAGPipeline`. |
| `app/retrieval/semantic.py` | Dense similarity search wrapper | `SemanticRetriever.retrieve()` | Calls `EmbeddingService.embed_query()` and `QdrantVectorStore.search()`. |
| `app/retrieval/bm25.py` | In-memory per-user BM25 keyword search + Qdrant resync | `BM25Retriever`, `tokenize_legal_text()`, `index_chunks()`, `sync_from_vectorstore()`, `retrieve()` | Uses `rank_bm25.BM25Okapi`; called by `IngestionPipeline`, `HybridRetriever`, and `RetrievalPipeline`. |
| `app/retrieval/hybrid.py` | Combines Semantic + BM25 via RRF and invokes reranker | `HybridRetriever`, `reciprocal_rank_fusion()` | Calls `SemanticRetriever`, `BM25Retriever`, and optional `CrossEncoderReranker`. |
| `app/reranking/reranker.py` & `exceptions.py` | Cross-Encoder pair scoring, NaN/Inf rejection, user isolation check | `CrossEncoderReranker`, `get_cross_encoder()`, `rerank()`, `BaseReranker` | Uses `sentence_transformers.CrossEncoder`; called by `HybridRetriever`. |

---

## 5. Generation, Orchestration, Legal Analysis & Reports

| File Path | Responsibility | Important Classes / Functions | Calls / Called By |
|---|---|---|---|
| `app/generation/client.py` | Google Gen AI SDK client caching, timeouts, retries, error classification | `BaseLLMClient` (Protocol), `GeminiClient`, `get_genai_client()`, `_classify_provider_error()` | Called by `GenerationService`, `ClauseExtractor`, `RiskAnalyzer`, `ContractComparator`. |
| `app/generation/prompts.py` | XML untrusted-data envelope & delimiter sanitization | `SYSTEM_INSTRUCTION`, `sanitize_untrusted_delimiters()`, `build_grounded_context()` | Called by `GenerationService.generate_answer()`. |
| `app/generation/citations.py` | JSON parsing, source ID verification, hallucinated page detection | `parse_structured_llm_output()`, `validate_and_build_citations()` | Called by `GenerationService.generate_answer()`. |
| `app/generation/service.py` | Grounded generation with 1-retry correction loop & leak guard | `GenerationService.generate_answer()` | Calls `prompts.py`, `GeminiClient`, `citations.py`, `redact_secrets()`. |
| `app/pipeline/rag_pipeline.py` | Top-level facade connecting storage, RAG, chat, analysis, comparison & PDFs | `RAGPipeline` (methods: `ingest_upload`, `ask_with_history`, `extract_document_clauses`, `analyze_document_risks`, `compare_documents`, `generate_pdf_report`, etc.) | Held on `app.state.rag_pipeline` and called by every API route. |
| `app/pipeline/ingestion_pipeline.py` | Staged upload validation -> extraction -> vector/BM25 indexing + rollback | `DocumentIngestionPipeline` (`ingest_upload`, `ingest_file`, `_ingest_validated_source`, `delete_document`) | Updates `ProcessingJobStore` and `DocumentStore`. |
| `app/pipeline/retrieval_pipeline.py` | BM25 cold-start Qdrant sync + hybrid retrieval coordination | `RetrievalPipeline` (`ensure_bm25_synced`, `retrieve`) | Called by `RAGPipeline.retrieve_for_query()` and `Runner`. |
| `app/pipeline/conversation_store.py` & `document_store.py` | Protocols + JSON fallback repositories + follow-up query expander | `ConversationStoreProtocol`, `LocalConversationStore`, `contextualize_followup_query()`, `DocumentStoreProtocol`, `LocalDocumentStore` | Used directly in `json` mode; Protocols implemented in SQL by `database/stores.py`. |
| `app/legal_analysis/clause_extractor.py` | 10-category legal clause extraction with batched chunk processing | `ClauseExtractor`, `normalize_clause_category()`, `CLAUSE_CATEGORIES` | Called by `RAGPipeline.extract_document_clauses()`. |
| `app/legal_analysis/risk_analyzer.py` | Preliminary Low/Medium/High risk screening & counsel questions | `RiskAnalyzer`, `normalize_risk_severity()`, `normalize_risk_category()` | Called by `RAGPipeline.analyze_document_risks()`. |
| `app/legal_analysis/comparator.py` | Side-by-side comparison separating facts from AI interpretation | `ContractComparator`, `normalize_change_type()`, `normalize_focus_area()` | Called by `RAGPipeline.compare_documents()`. |
| `app/reports/pdf_generator.py` & `report_store.py` | ReportLab PDF rendering + path-safe report persistence | `PDFReportGenerator`, `_safe_xml()`, `LocalReportStore` | Called by `RAGPipeline.generate_pdf_report()`. |

---

## 6. Database, Auth, Security & Evaluation (`backend/app/`)

| File Path | Responsibility | Important Classes / Functions | Calls / Called By |
|---|---|---|---|
| `app/auth/security.py` | bcrypt hashing & PyJWT HS256/384/512 creation + verification | `validate_password_strength()`, `hash_password()`, `verify_password()`, `validate_jwt_configuration()`, `create_access_token()`, `decode_access_token()` | Called by `AuthService` (`app/auth/service.py`). |
| `app/auth/service.py` | Account registration, timing-safe login, active-user check, password rotation | `AuthService` (`register`, `login`, `authenticate_token`, `update_profile`, `change_password`) | Called by `api/dependencies.py` and `routes/auth.py`. |
| `app/security/guards.py` | Path traversal defense, identifier regex, secret masking, injection regex | `validate_identifier()`, `sanitize_filename()`, `safe_join_directory()`, `validate_path_within()`, `redact_secrets()`, `detect_prompt_injection_signals()`, `SecretMaskingFilter` | Used across ingestion, stores, Qdrant, errors, generation, and reports. |
| `app/security/rate_limit.py` | `slowapi` per-IP rate limiting tiers | `limiter`, `rate_limit_key()`, `auth_rate_limit()`, `upload_rate_limit()`, `ai_rate_limit()` | Wired into `main.py` and route decorators. |
| `app/database/base.py` & `session.py` | Declarative base (`JSONType`, `TZDateTime`), naming convention, SQLAlchemy `DatabaseManager` | `Base`, `JSONType`, `TZDateTime`, `create_configured_engine()`, `DatabaseManager` | Imports ORM models and opens transactional `session_scope()`. |
| `app/database/orm_models.py` | 10 relational SQLAlchemy 2.0 tables | `UserORM`, `DocumentORM`, `ProcessingJobORM`, `ConversationORM`, `MessageORM`, `AnalysisResultORM`, `ExtractedClauseORM`, `RiskFindingORM`, `ContractComparisonORM`, `ReportORM` | Used by Alembic migrations, `user_store.py`, and `stores.py`. |
| `app/database/user_store.py` & `stores.py` | SQL repositories implementing all store Protocols with ownership constraints | `SQLUserStore`, `SQLDocumentStore`, `SQLProcessingJobStore`, `SQLConversationStore`, `SQLAnalysisStore`, `SQLComparisonStore`, `SQLReportStore` | Selected automatically by `RAGPipeline` when `PERSISTENCE_BACKEND=sql`. |
| `app/database/migrate_json.py` | Idempotent Phase 10–15 JSON -> SQL migration utility | `migrate_json_registries_to_sql()`, `JsonMigrationSummary` | Reads legacy `*_registry.json` files non-destructively and verifies counts. |
| `backend/alembic/versions/0001_initial_schema.py` | Schema migration `0001` | `upgrade()`, `downgrade()` | Run via `alembic upgrade head`. |
| `app/evaluation/models.py` & `runner.py` | RAG evaluation metrics benchmark & report writer | `EvaluationDataset`, `EvaluationReport`, `run_evaluation()`, `DeterministicEvalMockLLM` | Reads `evaluation_dataset/legal_qa_dataset.json`; run standalone or via `tests/test_evaluation.py`. |

---

## 7. Frontend Files (`frontend/src/`)

| File Path | Responsibility | Key Exports | Backend Endpoints Consumed |
|---|---|---|---|
| `src/main.jsx` & `src/App.jsx` | React mount, `ToastProvider`, `AuthProvider`, React Router routes | `App` | Mounts all public & `ProtectedRoute` workspace routes. |
| `src/services/api.js` | Axios instance, JWT storage, error parser, endpoint clients | `tokenStorage`, `apiClient`, `systemApi`, `authApi`, `documentsApi`, `chatApi`, `analysisApi`, `comparisonsApi`, `reportsApi`, `triggerBlobDownload` | All FastAPI `/health` and `/api/v1/*` routes. |
| `src/context/AuthContext.jsx` & `hooks/useAuth.js` | JWT session verification on load, `login`, `register`, `logout`, `updateProfile` | `AuthProvider`, `useAuth` | `/api/v1/auth/me`, `/login`, `/register`. |
| `src/context/ToastContext.jsx` & `hooks/useToast.js` | Global animated toast notification queue | `ToastProvider`, `useToast` | Pure frontend UX. |
| `src/components/Layout.jsx` & `BrandLogo.jsx` | Collapsible dark-navy sidebar, mobile drawer, top bar, custom SVG brand mark | `Layout`, `BrandMark` | Reads `user` from `useAuth`. |
| `src/components/ProtectedRoute.jsx` & `StatusBanner.jsx` | Route guard redirect + alert banners & `LegalDisclaimer` | `ProtectedRoute`, `StatusBanner`, `LegalDisclaimer` | Redirects unauthenticated users to `/login`. |
| `src/components/ui/*` | Reusable design system primitives | `Button`, `IconButton`, `Input`, `PasswordInput`, `SearchInput`, `Select`, `Textarea`, `Badge`, `StatusBadge`, `RiskBadge`, `FileTypeBadge`, `Card`, `StatCard`, `Tabs`, `Modal`, `ConfirmDialog`, `PromptDialog`, `Tooltip`, `Skeleton`, `PageHeader`, `EmptyState`, `ErrorState`, `MarkdownContent` | Pure presentational / interactive primitives. |
| `src/pages/LandingPage.jsx`, `LoginPage.jsx`, `RegisterPage.jsx` | Public entry & authentication UI | `LandingPage`, `LoginPage`, `RegisterPage` | `authApi.login`, `authApi.register`. |
| `src/pages/DashboardPage.jsx` | KPI cards, health bar, quick actions, recent activity feeds | `DashboardPage` | `documentsApi`, `chatApi`, `comparisonsApi`, `reportsApi`, `systemApi`. |
| `src/pages/DocumentUploadPage.jsx`, `DocumentLibraryPage.jsx`, `DocumentViewerPage.jsx`, `ProcessingJobsPage.jsx` | Full document management & chunk/file inspection | `DocumentUploadPage`, `DocumentLibraryPage`, `DocumentViewerPage`, `ProcessingJobsPage` | `/api/v1/documents/*`. |
| `src/pages/ChatPage.jsx` | Multi-turn contract Q&A with markdown answers & source citations | `ChatPage` | `/api/v1/chat/*`, `/api/v1/documents`. |
| `src/pages/ClauseAnalysisPage.jsx`, `RiskAnalysisPage.jsx` | 10-category clauses & Low/Medium/High screening UI | `ClauseAnalysisPage`, `RiskAnalysisPage` | `/api/v1/analysis/*`. |
| `src/pages/ComparisonPage.jsx`, `ReportsPage.jsx`, `SettingsPage.jsx` | Contract diffs, PDF export/download, user profile & password UI | `ComparisonPage`, `ReportsPage`, `SettingsPage` | `/api/v1/comparisons/*`, `/api/v1/reports/*`, `/api/v1/auth/*`, `/health`. |
