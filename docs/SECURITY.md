# Security Architecture & Decisions

This document tracks implemented security protections, dependency vulnerability audit findings, and protections planned for upcoming phases.

## 1. Implemented Protections (Phases 1–9)

1. **Strict File Validation & Integrity (`backend/app/ingestion/validator.py`)**
   - Enforces extension allowlist (`.pdf`, `.docx`, `.txt`), zero-byte rejection, configurable size limits (`MAX_FILE_SIZE_MB=25`), PDF `%PDF-` signature checks, DOCX ZIP structure verification (`[Content_Types].xml`, `word/document.xml`), and binary null-byte guards for `.txt`.
   - Computes SHA-256 digests and safely rejects corrupted or encrypted/password-protected PDFs.

2. **Path Traversal & Arbitrary File Access Prevention (`backend/app/security/guards.py`)**
   - `sanitize_filename` strips directory prefixes, null bytes, and unsafe characters.
   - `safe_join_directory` and `validate_path_within` resolve paths and enforce `is_relative_to` containment within allowed directories.

3. **Secret Management & Safe Logging (`backend/app/config.py`, `backend/app/security/guards.py`, `backend/app/generation/`)**
   - Secrets (`GEMINI_API_KEY`, `QDRANT_API_KEY`) live only in backend environment variables / `.env` (excluded via `.gitignore`), never hardcoded or exposed to frontend JavaScript/React.
   - `GeminiClient` hashes keys before caching SDK clients and masks secrets in all exceptions and logs.
   - `SecretMaskingFilter`, `redact_secrets`, and `sanitize_for_log` prevent logging API keys, bearer tokens, user queries, or confidential legal document contents across embeddings, vectorstore, retrieval, reranking, and generation.

4. **User-Level & Document-Level Isolation (`backend/app/vectorstore/`, `backend/app/retrieval/`, `backend/app/reranking/`)**
   - Every Qdrant point stores `user_id` and `document_id` with a deterministic UUIDv5 scoped to `(user_id, document_id, chunk_id)`.
   - `RetrievalAuthContext` enforces `verified_by_server=True` and validated identifiers (`^[a-zA-Z0-9._:-]{1,128}$`).
   - `RetrievalFilters` uses Pydantic `extra="forbid"` and intentionally excludes `user_id` so an untrusted client filter payload can never spoof another user's ID.
   - `QdrantVectorStore`, `BM25Retriever`, and `CrossEncoderReranker` validate `authorized_user` ownership so cross-user chunks are rejected before scoring or returning results.

5. **Untrusted Evidence, Prompt-Injection Isolation & Citation Verification (`backend/app/generation/`)**
   - **Structural separation (not keyword-only):** `SYSTEM_INSTRUCTION` is passed via Gemini's dedicated `system_instruction` channel, separated from `<user_question>` and `<untrusted_evidence_sources>`.
   - **Delimiter escaping:** `sanitize_untrusted_delimiters` neutralizes XML envelope tags inside retrieved document text so adversarial documents cannot break out of evidence blocks.
   - **Strict citation & page verification:** Every cited `source_id` / `chunk_id` is verified against the actual chunks supplied to Gemini; fabricated citations are stripped, unsupported claims trigger strict regeneration/flagging, and hallucinated page numbers (including any invented page numbers on unpaginated DOCX/TXT files) are flagged.
   - **Output leak defense:** Model answers are passed through `redact_secrets` and checked for leaked prompt-boundary markers.

6. **End-to-End Pipeline, Conversation History, Legal Analysis, Comparison & PDF Reports (`backend/app/pipeline/`, `backend/app/legal_analysis/`, `backend/app/reports/`, `backend/app/api/`)**
   - `ChatAskRequest`, `ConversationCreateRequest`, `ContractCompareRequest`, and `ReportGenerateRequest` use Pydantic `extra="forbid"` so clients cannot inject `user_id` or unknown fields.
   - `LocalConversationStore`, `LocalAnalysisStore`, `LocalComparisonStore`, and `LocalReportStore` scope every record by `user_id::resource_id` and validate identifiers via `validate_identifier`, preventing cross-user access to conversations, analyses, comparisons, or PDF reports.
   - `ClauseExtractor`, `RiskAnalyzer`, and `ContractComparator` apply `sanitize_untrusted_delimiters`, verify every `source_id` (and dual `contract_a_source_id` / `contract_b_source_id`) against supplied chunks, reject fabricated citations, avoid inventing DOCX/TXT page numbers, distinguish observed differences from AI interpretations, and frame all findings as screening indicators rather than legal advice.
   - `PDFReportGenerator` escapes XML markup (`xml.sax.saxutils.escape`) and applies `redact_secrets` before rendering any user document excerpt into ReportLab Platypus paragraphs, preventing markup injection and accidental secret leakage into downloaded PDFs.
   - `LocalReportStore.get_download_path` validates `user_id` and `report_id` and enforces `validate_path_within` containment inside the user's report directory; `/api/v1/reports/{report_id}/download` serves `application/pdf` attachments with `X-Content-Type-Options: nosniff` and never exposes internal `stored_path` fields in API metadata responses.
   - Deleting a document (`DELETE /api/v1/documents/{document_id}`) cascades cleanup across vectors, BM25 index, stored analyses, and generated PDF reports.
   - `get_current_user_context` authenticates callers via signed Bearer JWTs by default (`AUTH_REQUIRED=true`); local dev fallback (`DEFAULT_LOCAL_USER_ID`) is disabled by default and allowed only when explicitly opted in for `development`/`test`.
   - Uploaded files are size-bounded during async read (`max_file_size_bytes + 1`), sanitized via `sanitize_filename`, and stored under `UPLOAD_DIR / user_id` without exposing `stored_path` in API responses.
   - Centralized FastAPI exception handlers (`backend/app/api/errors.py`) strip filesystem paths and secrets and omit stack traces from client JSON responses.

7. **Relational Isolation & JWT Authentication (`backend/app/database/`, `backend/app/auth/`)**
   - **Database ownership constraints:** SQLAlchemy ORM tables (`users`, `documents`, `processing_jobs`, `conversations`, `messages`, `analysis_results`, `extracted_clauses`, `risk_findings`, `contract_comparisons`, `reports`) use parameterized ORM queries and composite foreign keys (`(user_id, document_id)` and `(user_id, conversation_id)`) so cross-user links are blocked by the database engine itself (`IntegrityError`).
   - **Password security (`bcrypt`):** Passwords require strength validation and are never logged, stored in plaintext, or returned by `/auth/register`, `/auth/login`, or `/auth/me`; missing-user login checks run a constant-time dummy `bcrypt.checkpw` check to reduce email-enumeration timing signals.
   - **JWT security (`pyjwt`):** Access tokens are signed with `HS256`/`HS384`/`HS512` only, require `sub`, `exp`, `iat`, and `token_type="access"`, reject `alg=none`, verify active user status against `users.is_active`, and fail closed in `APP_ENV=production` if `JWT_SECRET_KEY` is missing/weak or `AUTH_REQUIRED=false`.

8. **Phase 20 Hardening (`backend/app/security/rate_limit.py`, `backend/app/main.py`, `frontend/nginx.conf`, Docker)**
   - **Rate Limiting (`slowapi`):** Enforces per-client limits across global requests (`200/minute`), auth endpoints (`20/minute`), document uploads (`30/minute`), and AI generation/analysis/comparison/report endpoints (`60/minute`), returning `429` (`error_code="rate_limit_exceeded"`) with `Retry-After`.
   - **HTTP Security Headers:** API responses set `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (exempting `/docs`, `/redoc`, `/openapi.json`), `Cache-Control: no-store` on `/api/v1/auth/*`, and `Strict-Transport-Security` when `APP_ENV=production`. Nginx (`frontend/nginx.conf`) adds frontend CSP (`object-src 'none'`, `base-uri 'self'`) and frame protections.
   - **Production Fail-Closed Config (`backend/app/config.py`):** `APP_ENV=production` refuses startup if `DEBUG=true`, `AUTH_REQUIRED=false`, `ALLOW_LOCAL_DEV_AUTH_FALLBACK=true`, `RATE_LIMIT_ENABLED=false`, `CORS_ORIGINS` includes `*`, or `JWT_SECRET_KEY` lacks length/entropy.
   - **Browser Token Storage (`sessionStorage`) & XSS Considerations:** Keeping Bearer JWTs in `sessionStorage` (instead of `localStorage`) limits persistence to the browser tab session and avoids URL query-string leakage (`Authorization: Bearer` headers + blob downloads are used everywhere), while React auto-escaping + strict Nginx CSP + avoiding `dangerouslySetInnerHTML` reduce XSS surface. However, any JavaScript running in the same origin can still read `sessionStorage`; migrating to `HttpOnly; Secure; SameSite=Lax` cookies with CSRF tokens is recommended before multi-tenant internet deployment.
   - **Container Hardening (`backend/Dockerfile`):** Runs FastAPI as non-root `appuser` and executes `alembic upgrade head` before `uvicorn`.

9. **Remaining Security & Deployment Limitations**
   - Live PostgreSQL and Docker Compose execution await a host with Docker Desktop / PostgreSQL Server installed (`docker` and `psql` were unavailable on this workstation).
   - Public HTTPS/TLS termination (reverse proxy/load balancer with Let's Encrypt or managed TLS) must wrap the Nginx/Docker stack before external deployment.
   - No LLM prompt defense is 100% immune to novel semantic jailbreaks; retrieved text is never wired to privileged tool execution, and human attorney review remains essential.

---

## 2. Dependency Vulnerability Audit Findings

**Audit Scope:** Audited `backend/requirements.txt` and the installed shared virtual environment (`C:\visual studio programs\.venv`) using `pip-audit 2.10.1` without modifying unrelated shared packages.

- `pip-audit -r backend/requirements.txt`: **0 known vulnerabilities** (because `requirements.txt` specifies `>=` minimum bounds that resolve to patched versions on a clean install).
- Installed `.venv` scan (`pip-audit`): reported **74 advisories across 10 packages**, categorized below to distinguish project dependencies from unrelated shared packages:

### A. Direct Project Dependencies (`backend/requirements.txt`)
- **0 known vulnerabilities** in installed direct dependencies (`fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `python-dotenv`, `python-multipart`, `pymupdf`, `python-docx`, `SQLAlchemy`, `sentence-transformers`, `qdrant-client`, `rank-bm25`, `pytest`, `httpx`, `pip-audit`).

### B. Transitive Project Dependencies (in shared `.venv` — Unresolved Until Dedicated Venv / Safe Upgrade)
| Package | Installed | Advisory Count / IDs | Severity / Risk Note | Recommended Safe Version |
|---|---|---|---|---|
| `filelock` | `3.32.4` | 35 (`CVE-2026-112907`..`CVE-2026-144405`) | Medium–High (symlink/TOCTOU lock-file races in shared temp dirs; transitive via `huggingface_hub` / `torch`) | `>=4.3.0` |
| `aiohttp` | `3.14.3` | 17 (`PYSEC-2026-4365`..`4400`) | Medium–High (HTTP client/server parser & request smuggling issues; transitive/optional via `fsspec` / HF ecosystem) | `>=3.14.4` |
| `urllib3` | `2.7.0` | 3 (`PYSEC-2026-4175`..`4177`) | Medium (HTTP redirect/header handling; transitive via `requests` / `qdrant-client`) | `>=2.8.0` |
| `opentelemetry-api` | `1.44.0` | 2 (`CVE-2026-114603`, `CVE-2026-126360`) | Low–Medium (telemetry handling; transitive/optional in `.venv`) | `>=1.45.2` |
| `certifi` | `2026.7.22` | 1 (`PYSEC-2026-4320`) | Low–Medium (CA bundle update; transitive via `requests` / `httpx`) | `>=2026.10.18` |
| `multidict` | `6.7.1` | 1 (`PYSEC-2026-4244`) | Medium (transitive via `aiohttp`) | `>=6.9.1` |
| `setuptools` | `84.0.0` | 1 (`GHSA-xmj3-9gf7-h52w`) | Low–Medium (build-time packaging; transitive via `torch`) | `>=84.1.0` |

### C. Unrelated Packages in Shared `.venv` (Not Used by This Project)
| Package | Installed | Advisories | Safe Version / Action |
|---|---|---|---|
| `langgraph-sdk` | `0.4.2` | 2 (`PYSEC-2026-4240`, `CVE-2026-118667`) | `>=0.4.6` (unused; LangChain/LangGraph excluded by design) |
| `oauthlib` | `3.3.1` | 2 (`PYSEC-2026-4114`, `CVE-2026-49272`) | `>=4.0.1` (unused by this project) |
| `orjson` | `3.12.0` | 4 (`PYSEC-2026-4403`..`4406`) | No fix version published in OSV at scan time; unused directly by this project |

> **Recommendation:** Create a dedicated project `.venv` from `backend/requirements.txt` before deployment (or upgrade `certifi>=2026.10.18`, `urllib3>=2.8.0`, `filelock>=4.3.0`, `aiohttp>=3.14.4`, `multidict>=6.9.1`, `setuptools>=84.1.0`, `opentelemetry-api>=1.45.2` in a dedicated environment) and re-run `pip-audit`.

---

## 3. Planned Protections (Later Phases)

- **Phases 9–20 (Implemented in Application/Config):** System/untrusted-data prompt delimiters, citation verification, output sanitization, `bcrypt` password hashing, `PyJWT` auth, composite ownership FKs, `slowapi` rate limiting, HTTP/Nginx security headers, production fail-closed validation, and non-root Dockerfiles + Compose stack.
- **External Infrastructure Required Before Production Launch:** Live PostgreSQL & Docker verification, TLS/HTTPS reverse proxy termination, `HttpOnly` cookie session upgrade if strict XSS token isolation is required, and a dedicated locked Python virtualenv without shared transitive advisories.
