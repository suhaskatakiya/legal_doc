"""Centralized, secret-safe exception handlers for FastAPI endpoints."""

import logging
import re

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.auth import (
    AuthConfigurationError,
    AuthenticationFailedError,
    InactiveUserError,
    PasswordValidationError,
)
from app.database import DuplicateUserEmailError
from app.embeddings import EmbeddingError
from app.generation import (
    GenerationError,
    InvalidGenerationInputError,
    LLMAuthenticationError,
    LLMQuotaExceededError,
    LLMRateLimitError,
    LLMTimeoutError,
    MissingAPIKeyError,
)
from app.ingestion import (
    CorruptedDocumentError,
    EmptyDocumentError,
    FileValidationError,
    IngestionError,
    UnsupportedFileTypeError,
)
from app.legal_analysis import (
    ComparisonNotFoundError,
    InvalidAnalysisInputError,
    LegalAnalysisError,
)
from app.pipeline import ConversationNotFoundError, DocumentNotFoundPipelineError
from app.reports import ReportError, ReportNotFoundError
from app.reranking import InvalidRerankerInputError, RerankingError
from app.retrieval import (
    EmptyQueryError,
    InvalidRetrievalConfigError,
    RetrievalAuthorizationError,
    RetrievalError,
)
from app.security import SecretMaskingFilter, SecurityValidationError, redact_secrets
from app.vectorstore import DuplicateDocumentError, VectorStoreError

logger = logging.getLogger(__name__)
if not any(isinstance(f, SecretMaskingFilter) for f in logger.filters):
    logger.addFilter(SecretMaskingFilter())

_PATH_LIKE_RE = re.compile(r"(?:[A-Za-z]:\\|/[a-zA-Z0-9._-]+/)[^\s'\",]+")


def _safe_user_detail(message: str, fallback: str) -> str:
    """Redact secrets and avoid leaking server filesystem paths to API clients."""
    cleaned = redact_secrets(message or "").strip()
    if not cleaned or _PATH_LIKE_RE.search(cleaned):
        return fallback
    return cleaned


def _json_error(status_code: int, error_code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "error_code": error_code},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe exception handlers mapping domain errors to clean HTTP responses."""

    @app.exception_handler(UnsupportedFileTypeError)
    async def handle_unsupported_file(_: Request, exc: UnsupportedFileTypeError) -> JSONResponse:
        return _json_error(
            status.HTTP_400_BAD_REQUEST,
            "unsupported_file_type",
            _safe_user_detail(str(exc), "Unsupported file type."),
        )

    @app.exception_handler(FileValidationError)
    async def handle_file_validation(_: Request, exc: FileValidationError) -> JSONResponse:
        msg = _safe_user_detail(str(exc), "File validation failed.")
        code = (
            status.HTTP_413_CONTENT_TOO_LARGE
            if "exceeds maximum" in msg.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        return _json_error(code, "file_validation_error", msg)

    @app.exception_handler(CorruptedDocumentError)
    @app.exception_handler(EmptyDocumentError)
    @app.exception_handler(IngestionError)
    async def handle_ingestion_error(_: Request, exc: IngestionError) -> JSONResponse:
        return _json_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "document_ingestion_error",
            _safe_user_detail(str(exc), "Unable to process uploaded document."),
        )

    @app.exception_handler(DuplicateUserEmailError)
    @app.exception_handler(DuplicateDocumentError)
    async def handle_duplicate_doc(_: Request, exc: Exception) -> JSONResponse:
        code = (
            "duplicate_email"
            if isinstance(exc, DuplicateUserEmailError)
            else "duplicate_document"
        )
        return _json_error(
            status.HTTP_409_CONFLICT,
            code,
            _safe_user_detail(str(exc), "Resource already exists."),
        )

    @app.exception_handler(DocumentNotFoundPipelineError)
    async def handle_not_found(_: Request, exc: DocumentNotFoundPipelineError) -> JSONResponse:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "document_not_found",
            _safe_user_detail(str(exc), "Document not found."),
        )

    @app.exception_handler(ConversationNotFoundError)
    async def handle_conv_not_found(_: Request, exc: ConversationNotFoundError) -> JSONResponse:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "conversation_not_found",
            _safe_user_detail(str(exc), "Conversation not found."),
        )

    @app.exception_handler(ComparisonNotFoundError)
    async def handle_cmp_not_found(_: Request, exc: ComparisonNotFoundError) -> JSONResponse:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "comparison_not_found",
            _safe_user_detail(str(exc), "Comparison not found."),
        )

    @app.exception_handler(ReportNotFoundError)
    async def handle_report_not_found(_: Request, exc: ReportNotFoundError) -> JSONResponse:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "report_not_found",
            _safe_user_detail(str(exc), "Report not found."),
        )

    @app.exception_handler(AuthenticationFailedError)
    async def handle_auth_failed(_: Request, exc: AuthenticationFailedError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "detail": _safe_user_detail(str(exc), "Authentication failed."),
                "error_code": "authentication_failed",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(InactiveUserError)
    @app.exception_handler(RetrievalAuthorizationError)
    @app.exception_handler(SecurityValidationError)
    async def handle_auth_security(_: Request, exc: Exception) -> JSONResponse:
        return _json_error(
            status.HTTP_403_FORBIDDEN,
            "authorization_or_security_error",
            _safe_user_detail(str(exc), "Request rejected by security validation."),
        )

    @app.exception_handler(PasswordValidationError)
    @app.exception_handler(EmptyQueryError)
    @app.exception_handler(InvalidAnalysisInputError)
    @app.exception_handler(InvalidGenerationInputError)
    @app.exception_handler(InvalidRerankerInputError)
    @app.exception_handler(InvalidRetrievalConfigError)
    @app.exception_handler(ValueError)
    async def handle_bad_request(_: Request, exc: Exception) -> JSONResponse:
        return _json_error(
            status.HTTP_400_BAD_REQUEST,
            "invalid_request",
            _safe_user_detail(str(exc), "Invalid request input."),
        )

    @app.exception_handler(AuthConfigurationError)
    @app.exception_handler(MissingAPIKeyError)
    async def handle_missing_key(_: Request, exc: Exception) -> JSONResponse:
        return _json_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "service_not_configured"
            if isinstance(exc, AuthConfigurationError)
            else "llm_not_configured",
            _safe_user_detail(
                str(exc),
                "Required backend security or AI service is not configured on the server.",
            ),
        )

    @app.exception_handler(LLMAuthenticationError)
    async def handle_llm_auth(_: Request, exc: LLMAuthenticationError) -> JSONResponse:
        return _json_error(
            status.HTTP_502_BAD_GATEWAY,
            "llm_authentication_failed",
            "LLM provider authentication failed.",
        )

    @app.exception_handler(RateLimitExceeded)
    async def handle_slowapi_rate_limit(_: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "detail": "Too many requests. Please slow down and try again shortly.",
                "error_code": "rate_limit_exceeded",
            },
            headers={"Retry-After": "60"},
        )

    @app.exception_handler(LLMRateLimitError)
    @app.exception_handler(LLMQuotaExceededError)
    async def handle_llm_quota(_: Request, exc: GenerationError) -> JSONResponse:
        return _json_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "llm_rate_or_quota_exceeded",
            _safe_user_detail(str(exc), "LLM rate or quota limit reached."),
        )

    @app.exception_handler(LLMTimeoutError)
    async def handle_llm_timeout(_: Request, exc: LLMTimeoutError) -> JSONResponse:
        return _json_error(
            status.HTTP_504_GATEWAY_TIMEOUT,
            "llm_timeout",
            "LLM request timed out. Please try again.",
        )

    @app.exception_handler(EmbeddingError)
    @app.exception_handler(VectorStoreError)
    @app.exception_handler(RetrievalError)
    @app.exception_handler(RerankingError)
    @app.exception_handler(GenerationError)
    @app.exception_handler(LegalAnalysisError)
    @app.exception_handler(ReportError)
    async def handle_pipeline_error(_: Request, exc: Exception) -> JSONResponse:
        logger.warning("Pipeline service error (%s)", type(exc).__name__)
        return _json_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "pipeline_service_error",
            "A backend processing service is temporarily unavailable.",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled internal exception (%s)", type(exc).__name__)
        return _json_error(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal_server_error",
            "An unexpected internal error occurred.",
        )
