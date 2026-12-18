# Project Architecture — AI Legal Document Analyzer (`Legal Assistance AI`)

> **Study Note:** Every class, file path, route, database table, and pipeline stage in this document comes directly from inspecting the actual source code in `backend/`, `frontend/`, and `evaluation_dataset/`. Where an external service (such as Docker Engine or a live PostgreSQL server) was not available locally, that is noted explicitly.

---

## 1. What the Application Does & What Problem It Solves

Standard AI chatbots have two critical flaws when applied to contracts and legal agreements:
1. **Context-window limits & missed details:** Pasting long agreements blindly into an LLM degrades recall and misses subtle subclauses.
2. **Hallucination without provenance:** An ordinary LLM can invent clause numbers, fabricate terms, or misquote page numbers—dangerous in legal review where every claim must trace back to verifiable wording.

**AI Legal Document Analyzer (`Legal Assistance AI`)** solves this with a custom, LangChain-free **Hybrid Retrieval-Augmented Generation (RAG)** pipeline paired with structured analysis workflows:
- Users upload **PDF**, **DOCX**, or **TXT** agreements into an authenticated, user-isolated workspace.
- Documents are validated, parsed cleanly, preprocessed without altering legal meaning, split at legal clause boundaries, embedded with Sentence Transformers, and stored in **Qdrant** (dense vectors) and **BM25** (keyword corpus).
- Queries retrieve candidates using **Semantic Search + BM25 + Reciprocal Rank Fusion (RRF)** followed by **Cross-Encoder Reranking**, construct a **prompt-injection-hardened XML envelope**, call **Google Gemini**, and **validate every citation ID and page reference** before returning the answer.
- Beyond multi-turn Q&A chat, the platform provides **10-category Legal Clause Extraction**, **Low/Medium/High Risk Screening**, **Side-by-Side Contract Comparison**, and **Downloadable ReportLab PDF Dossiers**.

---

## 2. Technology Stack & Architectural Rationale

| Layer | Technology in Codebase | Why It Was Selected |
|---|---|---|
| **Frontend** | React 19, Vite 8, Tailwind CSS v4, React Router v7, Axios, Lucide React | Fast SPA compilation, utility styling with design tokens, client-side route protection, centralized JWT `Bearer` header injection & `401` handling in [frontend/src/services/api.js](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/services/api.js). |
| **Web API** | Python 3.13, FastAPI, Uvicorn, Pydantic v2, `slowapi` | Typed request/response schemas, automatic OpenAPI (`/docs`), dependency injection for `RAGPipeline` and JWT auth, and IP-based rate limiting. |
| **Document Ingestion** | PyMuPDF (`pymupdf`), `python-docx`, Python `unicodedata` | Preserves reliable page numbers for PDFs, detects explicit page breaks & tables in DOCX without inventing false page numbers, and detects likely scanned PDFs (`is_scanned_likely`). |
| **Embeddings & Reranking** | `sentence-transformers` (`BAAI/bge-small-en-v1.5`, `cross-encoder/ms-marco-MiniLM-L-6-v2`) | Local vector generation (384-dim for default bge-small) with thread-safe in-process caching + Cross-Encoder pair scoring for precision top-N evidence selection. |
| **Hybrid Retrieval** | `qdrant-client` + `rank-bm25` + custom RRF | Combines conceptual similarity (Qdrant cosine similarity) with exact legal identifier matching (`Section 4.2`, `non-compete`, amounts) using `BM25Okapi` and Reciprocal Rank Fusion. |
| **LLM Generation** | `google-genai` SDK (`gemini-3.5-flash-lite` default) | Official Google Gen AI Python SDK behind a swappable `BaseLLMClient` protocol with retries, backoff, and safe error classification. |
| **Persistence** | SQLAlchemy 2.0 ORM + Alembic + Qdrant + File Storage | Relational integrity & cascade deletes across 10 SQL tables (SQLite locally; PostgreSQL dialect supported via `postgresql+psycopg://`), Qdrant payload filtering for vectors, and user-isolated directories for raw uploads and PDFs. |
| **PDF Export** | ReportLab (`SimpleDocTemplate`) | Pure-Python vector PDF rendering with XML escaping (`_safe_xml`), secret redaction, page footers, and non-legal-advice disclaimers. |

---

## 3. High-Level System Architecture

```mermaid
flowchart LR
    Browser["React SPA (Vite / Nginx)"] -->|"HTTPS/HTTP + Bearer JWT"| API["FastAPI Backend (app.main)"]
    API -->|"Depends(get_current_user_context)"| Auth["AuthService (bcrypt + PyJWT HS256)"]
    API -->|"Rate Limits (slowapi)"| RL["Limiter & Security Headers"]
    API -->|"Delegates Business Logic"| Pipe["RAGPipeline Facade (app.pipeline)"]
    Pipe -->|"Metadata, Users, History, Analysis, Reports"| SQL["SQLAlchemy + Alembic (SQLite / PostgreSQL)"]
    Pipe -->|"Embeddings & Payload Search"| Qdrant["QdrantVectorStore (local / server)"]
    Pipe -->|"Keyword Corpus (synced from Qdrant)"| BM25["BM25Retriever (in-memory per user)"]
    Pipe -->|"Uploads & Generated PDFs"| Disk["User-Scoped Directories (data/uploads, data/reports)"]
    Pipe -->|"Grounded Prompts / JSON Output"| Gemini["GeminiClient (google-genai SDK)"]
```

### How Components Communicate
1. **Frontend -> Backend:** Every API call goes through Axios (`apiClient` in `frontend/src/services/api.js`), which attaches `Authorization: Bearer <token>` from `window.sessionStorage` (except public `/`, `/health`, `/api/v1/auth/login`, `/api/v1/auth/register`).
2. **FastAPI Dependency Injection -> Auth:** Protected route handlers depend on `get_current_user_context` (`backend/app/api/dependencies.py`), which validates runtime security, decodes the JWT with `AuthService.authenticate_token`, checks that the user exists and `is_active == True` in SQL, and constructs `RetrievalAuthContext(user_id=..., verified_by_server=True)`.
3. **API Routes -> `RAGPipeline`:** FastAPI initializes a shared `RAGPipeline` instance inside `lifespan` (`backend/app/main.py`) stored on `app.state.rag_pipeline`. Routes call methods on `RAGPipeline` passing `authorized_user=auth_user`.
4. **RAGPipeline -> Sub-Services & Repositories:** `RAGPipeline` coordinates `DocumentIngestionPipeline`, `RetrievalPipeline`, `GenerationService`, `ClauseExtractor`, `RiskAnalyzer`, `ContractComparator`, and `PDFReportGenerator`, persisting records via SQLAlchemy repositories (`SQLDocumentStore`, `SQLProcessingJobStore`, `SQLConversationStore`, `SQLAnalysisStore`, `SQLComparisonStore`, `SQLReportStore`) or Phase 10–15 local JSON stores when `PERSISTENCE_BACKEND=json`.

---

## 4. Complete Request-Response Lifecycle (Authenticated Endpoint)

```mermaid
sequenceDiagram
    participant U as React UI / Client
    participant MW as CORS + SlowAPI + Security Headers
    participant Dep as get_current_user_context
    participant R as FastAPI Route Handler
    participant P as RAGPipeline & Stores
    participant Err as Exception Handlers (errors.py)

    U->>MW: HTTP Request + Bearer JWT
    MW->>MW: Check rate limit (per client IP)
    alt Rate Limit Exceeded
        MW-->>U: 429 rate_limit_exceeded (Retry-After: 60)
    end
    MW->>Dep: Resolve dependencies
    Dep->>Dep: validate_runtime_security() & decode_access_token()
    Dep->>P: Lookup user_id & is_active in SQLUserStore
    Dep-->>R: RetrievalAuthContext(verified_by_server=True)
    R->>P: Execute domain call scoped to user_id
    alt Domain Error Raised
        P-->>Err: e.g., DocumentNotFoundPipelineError / MissingAPIKeyError
        Err-->>U: Sanitized JSON error (paths & secrets stripped)
    else Success
        P-->>R: Pydantic / Dataclass domain model
        R-->>MW: Validated Pydantic response JSON
        MW-->>U: Response + X-Content-Type-Options / X-Frame-Options / CSP
    end
```

---

## 5. Document Upload & Indexing Lifecycle

Executed by `POST /api/v1/documents/upload` -> `RAGPipeline.ingest_upload` -> `DocumentIngestionPipeline._ingest_validated_source`:

```mermaid
flowchart TD
    A["Upload Multipart File (max 25 MB checked via streamed read)"] --> B["sanitize_filename & extension check (.pdf, .docx, .txt)"]
    B --> C["Write to staging_<hex>_filename + create ProcessingJob (status=processing)"]
    C --> D["DocumentIngestor.ingest: validate_file (size + magic bytes %PDF-/ZIP XML/binary null check)"]
    D --> E["PyMuPDF / python-docx / UTF-8 decode + scanned PDF detection"]
    E --> F["Compute document_id = sha256[:16]; duplicate check per user_id"]
    F --> G["TextPreprocessor.preprocess: Unicode NFC, ligatures, whitespace, heading/clause detection"]
    G --> H["LegalChunker.chunk_document: <= 1000 chars, overlap 200 chars, preserve page_locator"]
    H --> I["EmbeddingService.embed_chunks: SentenceTransformer batch vectors"]
    I --> J["QdrantVectorStore.upsert_chunks: deterministic UUIDv5 point_id, payload + user_id"]
    J --> K["BM25Retriever.index_chunks: legal tokenization indexed under user_id"]
    K --> L["Atomic move to data/uploads/<user_id>/<doc_id>_<filename> + save SQL DocumentRecord"]
    L --> M["Update ProcessingJob (status=completed, 100%) -> Return DocumentUploadResponse (201)"]
```

**Rollback Guard:** In `DocumentIngestionPipeline._ingest_validated_source`, if BM25 indexing or final DB save fails *after* `upsert_chunks` succeeded, the pipeline calls `self.vector_store.delete_document(...)` and cleans up the newly created file so failed uploads never leave orphaned vectors or misleading completed records.

---

## 6. RAG Question-Answering Lifecycle

Executed by `POST /api/v1/chat/ask` -> `RAGPipeline.ask_with_history`:

1. **History Lookup & Follow-up Contextualization:**
   - If `conversation_id` is omitted, `ConversationStore` creates a new conversation scoped to `auth_user.user_id`.
   - `contextualize_followup_query` inspects short or pronoun-heavy follow-ups (e.g., `"Does it apply equally?"`) and prepends the previous user question strictly for retrieval search, while passing clean `conversation_history` (last 6 messages, truncated to 600 chars each) separately to Gemini.
2. **BM25 Cold-Start Sync (`RetrievalPipeline.ensure_bm25_synced`):**
   - If the in-memory `BM25Retriever` has 0 chunks for `user_id` (e.g., after server restart) and the Qdrant collection exists, `sync_from_vectorstore` scrolls all user chunks from Qdrant and rebuilds that user's BM25 index.
3. **Hybrid Retrieval (`HybridRetriever.retrieve`):**
   - **Semantic Search:** Embeds retrieval query via `EmbeddingService.embed_query` -> queries Qdrant with mandatory `user_id` filter + optional `document_ids` filter.
   - **BM25 Search:** Legal tokenizer indexes section IDs (`4.2`) and sub-tokens (`non-compete` -> `non`, `compete`), scoring via `BM25Okapi`.
   - **RRF Fusion:** Deduplicates `(user_id, document_id, chunk_id)` and sums `weight * 1 / (rrf_k + rank)` (`rrf_k = 60` default).
4. **Cross-Encoder Reranking (`CrossEncoderReranker.rerank`):**
   - Verifies no cross-user chunks exist, pairs `(query, chunk.text)` through `CrossEncoder.predict` in batches, validates numeric finiteness (rejects NaN/Inf in strict mode), sorts descending, and selects `top_k` (`5` default).
5. **Grounded Prompting & Generation (`GenerationService.generate_answer`):**
   - Wraps each chunk in `<untrusted_evidence_source source_id="S1" ...>` after neutralizing any XML breakout tags via `sanitize_untrusted_delimiters`.
   - Calls `GeminiClient.generate(..., response_mime_type="application/json")`.
6. **Citation Verification & Regeneration Guard (`citations.py`):**
   - Parses JSON response -> checks all `cited_source_ids`, `claims[].source_ids`, and inline `S\d+` tokens against `source_map`.
   - Strips nonexistent IDs, checks page numbers mentioned in text against pages actually present in retrieved sources, and runs **one strict regeneration pass** (`temperature=0.0`) if fabricated citations or unsupported claims are flagged.
   - Reconstructs `Citation` objects strictly from verified server metadata (never trusting LLM-returned filenames or page numbers) and appends `DEFAULT_LEGAL_DISCLAIMER`.
7. **Persistence:** Appends both user message and assistant message (with citations, excerpts, warnings) into `messages` and returns `ChatAskResponse`.

---

## 7. Legal Analysis & Contract Comparison Lifecycle

- **Clause Extraction (`POST /api/v1/analysis/{document_id}/clauses`):**
  - Checks cached `AnalysisResult` first unless `force_refresh=true`.
  - Scrolls ordered chunks from Qdrant for the owned document (`chunk_index` order), batches up to `15` chunks per Gemini call (`ClauseExtractor.extract_clauses`), normalizes categories into 10 canonical buckets (`termination`, `payment`, `confidentiality`, `liability`, `indemnification`, `intellectual_property`, `dispute_resolution`, `governing_law`, `non_compete`, `non_disclosure`), validates every `source_id`, and stores a versioned `AnalysisResultORM` + `ExtractedClauseORM` rows.
- **Risk Screening (`POST /api/v1/analysis/{document_id}/risks`):**
  - Ensures clause coverage is available if `include_clause_context=True`, sends up to `25` chunks + coverage summary to Gemini (`RiskAnalyzer.analyze_risks`), validates `severity` (`High`, `Medium`, `Low`), `category`, `reason_for_human_review`, `questions_for_lawyer`, and `source_id` (allowing `null` only for `potentially_missing_clause`), sorts `High -> Medium -> Low`, and persists `RiskFindingORM` rows.
- **Contract Comparison (`POST /api/v1/comparisons/compare`):**

```mermaid
sequenceDiagram
    participant API as POST /api/v1/comparisons/compare
    participant Pipe as RAGPipeline.compare_documents
    participant Q as QdrantVectorStore
    participant Cmp as ContractComparator
    participant LLM as GeminiClient
    participant DB as SQLComparisonStore

    API->>Pipe: document_a_id, document_b_id, auth_user
    Pipe->>Pipe: Verify ownership of BOTH docs via get_document()
    Pipe->>Q: list_document_chunks(doc_a) & list_document_chunks(doc_b)
    Pipe->>Cmp: compare_contracts(chunks_a, chunks_b)
    Cmp->>LLM: Prompt with <contract_a_sources> (A1..Am) & <contract_b_sources> (B1..Bn)
    LLM-->>Cmp: JSON with summary + differences[]
    Cmp->>Cmp: Validate change_type (added/removed/modified) & verify A/B source_ids
    Cmp-->>Pipe: ContractComparisonResult (observed_difference separated from ai_interpretation)
    Pipe->>DB: save_comparison() -> ContractComparisonORM
    DB-->>API: ContractComparisonResult (201 Created)
```

---

## 8. PDF Report Generation & Download Lifecycle

Executed by `POST /api/v1/reports/generate/{document_id}` and `GET /api/v1/reports/{report_id}/download`:

1. `RAGPipeline.generate_pdf_report` verifies ownership of `document_id`, fetches/runs `ClauseExtractionResult` (`include_clauses`) and `RiskAnalysisResult` (`include_risks`), and validates ownership of optional `comparison_id`.
2. `PDFReportGenerator.generate_document_report_bytes` renders sections using ReportLab (`LETTER` pagesize):
   - Document Summary table (with pagination accuracy notice for unpaginated DOCX/TXT)
   - Clause Coverage & Extracted Clauses with verbatim source quotes
   - Risk Screening Summary, Potentially Missing Clauses, and findings (`reason_for_human_review`, `questions_for_lawyer`)
   - Optional Contract Comparison section
   - Important Limitations & Legal Disclaimer
   - Every user/document string passes through `_safe_xml()` (secret redaction + XML escaping).
3. Bytes are written safely inside `data/reports/<user_id>/legal_report_<stem>_<report_id>.pdf` via `safe_join_directory`, metadata is persisted in `reports` table (`ReportORM`), and `/download` verifies path containment (`validate_path_within`) before returning `FileResponse(..., media_type="application/pdf", headers={"X-Content-Type-Options": "nosniff"})`.
