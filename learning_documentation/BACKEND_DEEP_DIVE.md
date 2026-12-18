# Backend Deep Dive

This guide explains how the Python backend in `backend/app/` is organized, how HTTP requests enter FastAPI, and how authentication, SQLAlchemy repositories, file storage, and error handling work together.

---

## 1. Python Project Structure & Configuration

The backend follows a modular **domain-package architecture** under `backend/app/`:
- **Boundary & Web layer:** `main.py`, `api/dependencies.py`, `api/errors.py`, `api/routes/`, `schemas/`
- **Core Orchestration:** `pipeline/` (`RAGPipeline`, `DocumentIngestionPipeline`, `RetrievalPipeline`, local JSON stores)
- **RAG Stages:** `ingestion/`, `preprocessing/`, `chunking/`, `embeddings/`, `vectorstore/`, `retrieval/`, `reranking/`, `generation/`
- **Domain Features:** `legal_analysis/` (clauses, risks, comparison), `reports/` (ReportLab PDF), `evaluation/` (Phase 19 metrics)
- **Cross-Cutting Infrastructure:** `auth/`, `database/`, `security/`, `config.py`

### Settings (`backend/app/config.py`)
- Uses `pydantic_settings.BaseSettings` (`Settings`) loading environment variables and `.env` files (`PROJECT_ROOT / ".env"`, `BACKEND_DIR / ".env"`).
- `Settings.DEBUG` defaults safely to `False`.
- `Settings.validate_runtime_security()` runs at startup and dependency resolution to **fail closed** in `APP_ENV="production"` if `DEBUG=True`, `AUTH_REQUIRED=False`, `ALLOW_LOCAL_DEV_AUTH_FALLBACK=True`, `RATE_LIMIT_ENABLED=False`, `CORS_ORIGINS` contains `"*"`, or `JWT_SECRET_KEY` is missing/weak/`< 32` chars.

---

## 2. FastAPI App Lifecycle, Middleware & Routes

In [backend/app/main.py](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/backend/app/main.py), `create_app(*, pipeline=None)` creates the FastAPI instance:
1. **Lifespan (`@asynccontextmanager`):** Calls `settings.validate_runtime_security()`, `settings.ensure_directories()`, initializes `app.state.rag_pipeline = RAGPipeline()` if not injected by a test, and calls `pipeline.close()` cleanly on shutdown (releasing Qdrant local file lock and disposing SQLAlchemy pool).
2. **Middleware Order & Responsibilities:**
   - `SlowAPIMiddleware` attaches `limiter` (`app.state.limiter = limiter`) for IP rate limiting.
   - `add_security_headers` HTTP middleware adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/v1/auth/*`, `Content-Security-Policy` (`default-src 'none'; frame-ancestors 'none'` except Swagger `/docs`, `/redoc`, `/openapi.json`), and `Strict-Transport-Security` in production.
   - `CORSMiddleware` restricts cross-origin browser requests to `settings.cors_origins_list` (default `http://localhost:5173`, `http://127.0.0.1:5173`) and exposes `Content-Disposition` for file downloads.

### Complete REST API Inventory & HTTP Status Codes

| Prefix / Route | Method | Auth | Rate Limit | Success Code | Error Codes |
|---|---|---|---|---|---|
| `/` & `/health` | `GET` | Public | Default | `200 OK` | `429` |
| `/api/v1/auth/register` | `POST` | Public | `auth_rate_limit` (20/m) | `201 Created` | `400`, `409 duplicate_email`, `429`, `503` |
| `/api/v1/auth/login` | `POST` | Public | `auth_rate_limit` (20/m) | `200 OK` | `401`, `403`, `429`, `503` |
| `/api/v1/auth/me` | `GET`, `PATCH` | JWT | Default | `200 OK` | `400`, `401`, `403` |
| `/api/v1/auth/change-password` | `POST` | JWT | `auth_rate_limit` | `200 OK` | `400`, `401`, `403`, `429` |
| `/api/v1/documents/upload` | `POST` | JWT | `upload_rate_limit` (30/m) | `201 Created` | `400`, `409`, `413`, `422`, `429` |
| `/api/v1/documents` & `/{id}` | `GET`, `DELETE` | JWT | Default | `200 OK` | `401`, `403`, `404` |
| `/api/v1/documents/{id}/chunks` & `/download` | `GET` | JWT | Default | `200 OK` | `401`, `403`, `404` |
| `/api/v1/documents/jobs` & `/jobs/{job_id}` | `GET` | JWT | Default | `200 OK` | `401`, `403`, `404` |
| `/api/v1/chat/conversations` & `/{id}` | `POST`, `GET`, `PATCH`, `DELETE` | JWT | Default | `201` / `200` | `400`, `401`, `403`, `404` |
| `/api/v1/chat/ask` | `POST` | JWT | `ai_rate_limit` (60/m) | `200 OK` | `400`, `403`, `404`, `429`, `503`, `504` |
| `/api/v1/analysis/{id}/clauses`, `/risks`, `/run` | `POST` | JWT | `ai_rate_limit` | `200 OK` | `403`, `404`, `429`, `503`, `504` |
| `/api/v1/analysis/{id}`, `/{id}/history`, `DELETE /{id}` | `GET`, `DELETE` | JWT | Default | `200 OK` | `403`, `404` |
| `/api/v1/comparisons/compare`, `""`, `/{id}` | `POST`, `GET`, `DELETE` | JWT | `ai_rate_limit` on `POST` | `201` / `200` | `400`, `403`, `404`, `429`, `503`, `504` |
| `/api/v1/reports/generate/{doc_id}`, `""`, `/{id}`, `/download`, `DELETE` | `POST`, `GET`, `DELETE` | JWT | `ai_rate_limit` on `POST` | `201` / `200` | `403`, `404`, `429`, `503`, `504` |

*(Note: Notice `/jobs` and `/jobs/{job_id}` in `routes/documents.py` are declared **before** `/{document_id}` so FastAPI does not mistake `"jobs"` for a `document_id`!)*

---

## 3. Pydantic Models & Dependency Injection

- **Pydantic v2 (`app/schemas/` + internal domain models):**
  - Every request body (e.g. `ChatAskRequest`, `UserRegisterRequest`, `ContractCompareRequest`) is automatically parsed and validated by FastAPI before the route function runs—returning `422` if required fields or types fail.
  - Every response uses `response_model=...` so unexpected internal attributes (like `password_hash` or local `stored_path`) are **never** serialized out to API callers! Note `DocumentInfoResponse` exposes `document_id`, `filename`, `file_type`, etc., omitting `stored_path` (`UserPublicRecord` omits `password_hash`).
- **Dependency Injection (`backend/app/api/dependencies.py`):**
  - `get_rag_pipeline(request)` fetches `request.app.state.rag_pipeline`.
  - `get_auth_service(pipeline)` wraps `pipeline.user_store` in `AuthService`.
  - `get_current_user_context(request, credentials, pipeline)`:
    - Reads `HTTPBearer(auto_error=False)`.
    - **Never reads any user ID from request JSON, query params, or custom headers.**
    - Decodes the JWT (`AuthService.authenticate_token`), caches the `UserPublicRecord` on `request.state.authenticated_user`, and returns `RetrievalAuthContext(user_id=user.user_id, verified_by_server=True)`.
    - Local dev fallback only activates when **all three** hold: `APP_ENV in {"development", "test"}`, `AUTH_REQUIRED=False`, and `ALLOW_LOCAL_DEV_AUTH_FALLBACK=True`.

---

## 4. Services & Repository Pattern

Because the project started in Phases 10–15 with local JSON files and migrated to SQL in Phase 16 without breaking callers, persistence uses **Python `Protocol` interfaces**:
- `DocumentStoreProtocol`, `ProcessingJobStoreProtocol` (`pipeline/document_store.py`)
- `ConversationStoreProtocol` (`pipeline/conversation_store.py`)
- `AnalysisStoreProtocol`, `ComparisonStoreProtocol` (`legal_analysis/analysis_store.py`, `comparison_store.py`)
- `ReportStoreProtocol` (`reports/report_store.py`)

In `RAGPipeline.__init__()`:
- When `PERSISTENCE_BACKEND == "sql"` (the default), it instantiates `DatabaseManager` and wires `SQLDocumentStore`, `SQLProcessingJobStore`, `SQLConversationStore`, `SQLAnalysisStore`, `SQLComparisonStore`, and `SQLReportStore`.
- Tests or legacy runs can inject `LocalDocumentStore` / `PERSISTENCE_BACKEND=json`, and `RAGPipeline` swaps seamlessly without changing any API route!

---

## 5. Authentication Deep Dive: bcrypt & PyJWT

### Password Hashing (`app/auth/security.py`)
1. `validate_password_strength()`: Requires non-empty string, `>= 8` chars, `<= 72` UTF-8 bytes (bcrypt's hard 72-byte limit!), at least 1 letter (`ch.isalpha()`) and 1 digit (`ch.isdigit()`).
2. `hash_password()`: Calls `bcrypt.hashpw(..., bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS))` (`12` rounds in production; tests override to `4` for speed). Notice bcrypt automatically embeds a random per-password salt inside the `$2b$...` hash string.
3. **Timing Side-Channel Guard (`AuthService.login`):** When an email is not found in `users`, `AuthService.login` still calls `verify_password(password, _DUMMY_BCRYPT_HASH)` before raising `"Invalid email or password."` so response timing doesn't reveal whether an email address is registered!

### JWT Access Tokens (`create_access_token` / `decode_access_token`)
1. Claims included: `sub` (validated `user_id`), `email`, `token_type="access"`, `jti` (unique UUID hex), `iat`, `exp` (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES = 60` default).
2. Verification enforces `algorithms=[algorithm]` (`HS256`/`HS384`/`HS512`, blocking `alg: none`) and `options={"require": ["sub", "exp", "iat", "token_type"]}`.
3. After decoding, `AuthService.authenticate_token()` queries the database to verify the user still exists and `user.is_active` is `True`.

---

## 6. File Handling & Safe Error Mapping

- **Streamed Size Check (`routes/documents.py`):** Reads at most `max_bytes + 1` bytes (`await file.read(max_bytes + 1)`) instead of buffering an arbitrary 2 GB upload into RAM!
- **Atomic Staging & Cleanup (`ingestion_pipeline.py`):** Writes bytes to `staging_<hex>_<safe_name>`, runs validation/extraction/chunking/embedding/Qdrant, and atomically replaces to `<document_id>_<safe_name>` inside `data/uploads/<user_id>/`.
- **Path Containment (`routes/documents.py` & `routes/reports.py`):** Downloads call `validate_path_within(..., allowed_root=user_dir)` and return `FileResponse` with `X-Content-Type-Options: nosniff`.
- **Centralized Error Handlers (`app/api/errors.py`):** Every custom domain exception maps cleanly to an HTTP status + `{"detail": ..., "error_code": ...}`. `_safe_user_detail()` calls `redact_secrets()` AND checks `_PATH_LIKE_RE`: if an internal error message contains a Windows `C:\...` or POSIX `/app/...` filesystem path, it replaces the message with a generic safe fallback so server paths and stack traces never leak to clients!
