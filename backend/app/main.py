"""FastAPI entrypoint for the AI Legal Document Analyzer backend."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware

from app.api.errors import register_exception_handlers
from app.api.routes import (
    analysis_router,
    auth_router,
    chat_router,
    comparisons_router,
    documents_router,
    reports_router,
)
from app.config import settings
from app.pipeline import RAGPipeline
from app.security import limiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Validate runtime security, initialize storage/RAGPipeline on startup, and release locks on shutdown."""
    settings.validate_runtime_security()
    settings.ensure_directories()
    if getattr(app.state, "rag_pipeline", None) is None:
        app.state.rag_pipeline = RAGPipeline()
    try:
        yield
    finally:
        pipeline: RAGPipeline | None = getattr(app.state, "rag_pipeline", None)
        if pipeline is not None:
            pipeline.close()


def create_app(*, pipeline: RAGPipeline | None = None) -> FastAPI:
    """Create and configure the FastAPI application (supports test pipeline injection)."""
    settings.validate_runtime_security()
    application = FastAPI(
        title=settings.APP_NAME,
        description="AI-powered legal document analysis system",
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    if pipeline is not None:
        application.state.rag_pipeline = pipeline
        limiter.reset()

    limiter.enabled = settings.RATE_LIMIT_ENABLED
    application.state.limiter = limiter
    application.add_middleware(SlowAPIMiddleware)

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if request.url.path.startswith("/api/v1/auth"):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path not in {"/docs", "/redoc", "/openapi.json"}:
            response.headers.setdefault(
                "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
            )
        if settings.APP_ENV == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    register_exception_handlers(application)
    application.include_router(auth_router)
    application.include_router(documents_router)
    application.include_router(chat_router)
    application.include_router(analysis_router)
    application.include_router(comparisons_router)
    application.include_router(reports_router)

    @application.get("/", tags=["System"])
    def home() -> dict[str, str]:
        return {
            "message": "Welcome to AI Legal Document Analyzer!",
            "status": "success",
        }

    @application.get("/health", tags=["System"])
    def health_check() -> dict[str, object]:
        return {
            "status": "healthy",
            "application": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "qdrant_mode": settings.QDRANT_MODE,
            "gemini_model": settings.GEMINI_MODEL,
            "gemini_configured": bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip()),
        }

    return application


app = create_app()
