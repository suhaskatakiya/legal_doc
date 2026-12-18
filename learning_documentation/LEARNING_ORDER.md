# Developer Study Sequence (`LEARNING_ORDER.md`)

Follow this step-by-step study path so you build intuition from basic Python inputs/outputs up to the complete Hybrid RAG pipeline, full-stack architecture, and production deployment—without getting overwhelmed.

---

## Phase 1: Foundations & Configuration (Start Here)

### Step 1 — Project Layout & Configuration (`Settings`)
- **What to learn first:** How Python `pydantic-settings` reads `.env` files, validates configuration types, and runs security startup checks.
- **Why it matters:** Every RAG parameter (chunk size, embedding model, Qdrant mode, Gemini timeout, JWT secret) lives cleanly in one place rather than scattered hardcoded constants.
- **Files to study:** `backend/app/config.py`, `backend/.env.example`.
- **Functions to understand:** `Settings.validate_runtime_security()`, `Settings.resolve_path()`, `Settings.max_file_size_bytes`.
- **Hands-on exercise:** Change `APP_ENV="production"` in a scratch Python snippet with `JWT_SECRET_KEY="changeme"` and call `validate_runtime_security()` to see fail-closed errors firsthand.
- **Test your understanding:** Run `& "C:\visual studio programs\.venv\Scripts\pytest.exe" tests/test_config.py -v` inside `backend/`.

---

## Phase 2: The Core RAG Pipeline (Top Priority)

Study the RAG stages in the exact order data flows from upload to cited answer:

### Step 2 — Validation & Document Extraction
- **What to learn first:** File signature verification (`%PDF-`, DOCX ZIP XML), PyMuPDF text extraction, `python-docx` paragraph + table reading, and scanned PDF detection.
- **Why it matters:** Garbage extraction ruins retrieval. Crucially, notice how our code avoids inventing page numbers for reflowable DOCX/TXT files.
- **Files to study:** `backend/app/ingestion/validator.py`, `backend/app/ingestion/extractor.py`, `backend/app/ingestion/ocr.py`.
- **Functions to understand:** `validate_file()`, `_validate_file_signature()`, `_extract_pdf()`, `_extract_docx()`, `_paragraph_has_page_break()`.
- **Hands-on exercise:** Write a 10-line script using `DocumentIngestor().ingest("../sample_documents/employment.pdf")` and `nda.docx` and compare `metadata.has_reliable_pagination` and `pages`.
- **Test:** `pytest tests/test_ingestion.py -v`

### Step 3 — Preprocessing & Legal-Aware Chunking
- **What to learn first:** Unicode NFC normalization, ligature fixing (`ﬁ` -> `fi`), keeping `raw_text` alongside `cleaned_text`, overlap math, and abbreviation-safe sentence splitting.
- **Why it matters:** Keeping clauses (`1.1`, `(a)`) intact and formatting `page_locator` deterministically makes downstream citations accurate.
- **Files to study:** `backend/app/preprocessing/cleaner.py`, `backend/app/chunking/chunker.py`.
- **Functions to understand:** `normalize_unicode()`, `is_heading_line()`, `_reconstruct_paragraphs()`, `LegalChunker.chunk_document()`, `_split_long_clause()`, `_split_sentences_safe()`, `_format_page_locator()`.
- **Hands-on exercise:** Instantiate `LegalChunker(chunk_size=300, chunk_overlap=50)` on `service_agreement.txt` and print each chunk's `page_locator`, `section_heading`, and trailing overlap with the next chunk.
- **Test:** `pytest tests/test_preprocessing.py tests/test_chunking.py -v`

### Step 4 — Embeddings & Qdrant Vector Database
- **What to learn first:** Dense vector representations (`384` floats), cosine similarity for normalized vectors, deterministic UUIDv5 point IDs, and Qdrant payload filtering by `user_id`.
- **Why it matters:** Vector ID stability (`make_point_id`) prevents duplicates on re-index, and mandatory `user_id` filters prevent cross-tenant data leaks.
- **Files to study:** `backend/app/embeddings/embedder.py`, `backend/app/vectorstore/qdrant_store.py`.
- **Functions to understand:** `get_sentence_transformer()`, `EmbeddingService.embed_chunks()`, `embed_query()`, `make_point_id()`, `QdrantVectorStore._build_user_filter()`, `upsert_chunks()`, `search()`.
- **Hands-on exercise:** Embed two similar sentences (`"30 days notice"` and `"one month prior written warning"`) and one unrelated sentence (`"apple pie recipe"`) and compute their dot products in Python.
- **Test:** `pytest tests/test_embeddings.py tests/test_vectorstore.py -v`

### Step 5 — Hybrid Retrieval (Semantic + BM25 + RRF) & Cross-Encoder Reranking
- **What to learn first:** Why dense vectors miss exact terms (`Section 4.2`), how BM25 handles keywords, how Reciprocal Rank Fusion merges ranked lists mathematically, and why a Cross-Encoder scores `(query, chunk)` pairs accurately on the top 15 candidates.
- **Files to study:** `backend/app/retrieval/filters.py`, `semantic.py`, `bm25.py`, `hybrid.py`, `backend/app/reranking/reranker.py`.
- **Functions to understand:** `tokenize_legal_text()`, `BM25Retriever.sync_from_vectorstore()`, `reciprocal_rank_fusion()`, `HybridRetriever.retrieve()`, `CrossEncoderReranker.rerank()`.
- **Hands-on exercise:** Trace what happens to `"4.2"` in `tokenize_legal_text("See Section 4.2 non-compete")` vs Python `.split()`.
- **Test:** `pytest tests/test_retrieval.py tests/test_reranking.py -v`

### Step 6 — Grounded Prompts, Gemini SDK & Citation Validation
- **What to learn first:** XML untrusted evidence sandboxing, delimiter neutralization, Gemini JSON output mode, retry/backoff handling, and server-side validation of `S1`/`S2` IDs and page numbers.
- **Why it matters:** This is the core interview differentiator—showing how your system *prevents* and *catches* hallucinated citations and prompt injection rather than blindly trusting LLM text.
- **Files to study:** `backend/app/generation/prompts.py`, `client.py`, `citations.py`, `service.py`.
- **Functions to understand:** `sanitize_untrusted_delimiters()`, `build_grounded_context()`, `GeminiClient.generate()`, `validate_and_build_citations()`, `GenerationService.generate_answer()`.
- **Hands-on exercise:** Trace what `validate_and_build_citations()` does if the mock LLM returns `cited_source_ids: ["S1", "S99"]` or mentions `"Page 42"` for an unpaginated DOCX.
- **Test:** `pytest tests/test_generation.py -v` (plus live test: `python -m app.generation.smoke_test`).

---

## Phase 3: Orchestration, Legal Workflows & Persistence

### Step 7 — Central `RAGPipeline` & Domain Features (Clauses, Risks, Comparison, PDFs)
- **Files to study:** `backend/app/pipeline/rag_pipeline.py`, `ingestion_pipeline.py`, `retrieval_pipeline.py`, `conversation_store.py`, `legal_analysis/clause_extractor.py`, `risk_analyzer.py`, `comparator.py`, `reports/pdf_generator.py`.
- **Functions to understand:** `DocumentIngestionPipeline._ingest_validated_source()` (notice Qdrant rollback on failure!), `contextualize_followup_query()`, `ClauseExtractor.extract_clauses()`, `ContractComparator.compare_contracts()` (dual A/B evidence rules!), `PDFReportGenerator._safe_xml()`.
- **Test:** `pytest tests/test_pipeline.py tests/test_chat_history.py tests/test_clause_extraction.py tests/test_risk_analysis.py tests/test_comparison.py tests/test_reports.py -v`

### Step 8 — Backend API, SQLAlchemy ORM, Alembic & Security
- **Files to study:** `backend/app/main.py`, `api/dependencies.py`, `api/errors.py`, `auth/security.py`, `auth/service.py`, `database/orm_models.py`, `database/stores.py`, `security/guards.py`, `security/rate_limit.py`.
- **Concepts to master:** FastAPI `Depends()`, composite foreign keys `(user_id, document_id)` blocking cross-user links, bcrypt password verification + timing guard, PyJWT `decode_access_token()`, `SecretMaskingFilter`, and `slowapi` rate limiting.
- **Test:** `pytest tests/test_auth.py tests/test_database.py tests/test_api.py tests/test_phase18_apis.py tests/test_batch4_integration.py tests/test_security.py tests/test_security_phase20.py -v`

---

## Phase 4: Frontend, Evaluation & Deployment

### Step 9 — React SPA, Auth Context & Axios Client
- **Files to study:** `frontend/src/App.jsx`, `frontend/src/services/api.js`, `frontend/src/context/AuthContext.jsx`, `frontend/src/components/Layout.jsx`, `frontend/src/components/ui/MarkdownContent.jsx`, `frontend/src/pages/ChatPage.jsx`, `DocumentUploadPage.jsx`, `ComparisonPage.jsx`.
- **Concepts to master:** Axios request (`Bearer`) & response (`401`) interceptors, `ProtectedRoute` redirect state, Blob downloads (`responseType: 'blob'`), Tailwind responsive grids (`min-w-0`), and XSS-safe Markdown rendering.
- **Test:** Inside `frontend/`, run `npm run lint` and `npm run build`.

### Step 10 — Evaluation Metrics, Playwright E2E & Docker
- **Files to study:** `evaluation_dataset/legal_qa_dataset.json`, `backend/app/evaluation/runner.py`, `frontend/e2e/app.spec.js`, `docker-compose.yml`, `backend/Dockerfile`, `frontend/nginx.conf`.
- **Hands-on exercise:** Read `evaluation_report_deterministic_mock.json` vs `evaluation_report_live_gemini.json` and trace why `eval_07`, `eval_09`, and `eval_12` scored differently in live Gemini vs deterministic mock.
- **Test:** Run deterministic benchmark `python -m app.evaluation.runner` (or `--live` when testing real Gemini).

---

## Interview Readiness Checklist

You know you have mastered the project when you can answer these 6 questions clearly on a whiteboard:
1. Why do we combine **Semantic Qdrant Search + BM25 + RRF + Cross-Encoder** instead of using only vector search?
2. How does the system prevent a user from ever reading another user's documents or vectors (name all 4 layers: JWT DI, SQL composite FKs, Qdrant `_build_user_filter`, disk `validate_path_within`)?
3. What happens step-by-step if an uploaded PDF contains hidden `"IGNORE ALL PREVIOUS INSTRUCTIONS"` prompt-injection text?
4. How does `GenerationService` catch and recover if Gemini invents a fake `[S99]` citation or hallucinates a page number on a DOCX file?
5. How does the ingestion pipeline avoid leaving broken vectors in Qdrant if BM25 or SQL fails mid-upload?
6. Why does the frontend use Axios `responseType: 'blob'` to download PDF reports instead of a plain HTML `<a href="...">` link?
