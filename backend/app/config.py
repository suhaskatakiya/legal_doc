"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve directory paths relative to this file: backend/app/config.py
APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "AI Legal Document Analyzer"
    APP_VERSION: str = "1.0.0"
    APP_ENV: Literal["development", "production", "test"] = "development"
    DEBUG: bool = False
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Temporary local fallback identity (only used when AUTH_REQUIRED=false & ALLOW_LOCAL_DEV_AUTH_FALLBACK=true in dev/test)
    DEFAULT_LOCAL_USER_ID: str = "local_dev_user"

    # Storage & Ingestion
    DATA_DIR: Path = Field(default=BACKEND_DIR / "data")
    UPLOAD_DIR: Path = Field(default=BACKEND_DIR / "data" / "uploads")
    REPORTS_DIR: Path = Field(default=BACKEND_DIR / "data" / "reports")
    MAX_FILE_SIZE_MB: int = Field(default=25, ge=1, le=200)
    ALLOWED_EXTENSIONS: tuple[str, ...] = (".pdf", ".docx", ".txt")
    SCANNED_PDF_MIN_CHARS_PER_PAGE: int = Field(default=30, ge=0)

    # Chunking
    CHUNK_SIZE: int = Field(default=1000, ge=100)
    CHUNK_OVERLAP: int = Field(default=200, ge=0)

    # Embeddings & Reranking
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_DEVICE: str | None = None
    EMBEDDING_BATCH_SIZE: int = Field(default=32, ge=1, le=256)
    EMBEDDING_NORMALIZE: bool = True
    EMBEDDING_DIMENSION: int | None = Field(default=None, ge=1)
    RERANKER_ENABLED: bool = True
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RERANKER_DEVICE: str | None = None
    RERANKER_BATCH_SIZE: int = Field(default=16, ge=1, le=256)
    RERANKER_CANDIDATE_TOP_K: int = Field(default=15, ge=1, le=200)
    RERANKER_TOP_K: int = Field(default=5, ge=1, le=100)
    RERANKER_MAX_LENGTH: int = Field(default=512, ge=64, le=4096)

    # Vector Database (Qdrant)
    QDRANT_MODE: Literal["local", "server"] = "local"
    QDRANT_LOCAL_PATH: Path = Field(default=BACKEND_DIR / "data" / "qdrant")
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION: str = "legal_documents"

    # Retrieval & Hybrid Search (Phase 7)
    RETRIEVAL_TOP_K: int = Field(default=5, ge=1, le=100)
    RETRIEVAL_SEMANTIC_TOP_K: int = Field(default=15, ge=1, le=200)
    RETRIEVAL_BM25_TOP_K: int = Field(default=15, ge=1, le=200)
    RRF_K: int = Field(default=60, ge=1, le=1000)
    RRF_SEMANTIC_WEIGHT: float = Field(default=1.0, ge=0.0)
    RRF_BM25_WEIGHT: float = Field(default=1.0, ge=0.0)

    # Gemini API (Phase 9)
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TEMPERATURE: float = Field(default=0.1, ge=0.0, le=2.0)
    GEMINI_MAX_OUTPUT_TOKENS: int = Field(default=1500, ge=64, le=8192)
    GEMINI_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0.0, le=300.0)
    GEMINI_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    GEMINI_RETRY_BACKOFF_SECONDS: float = Field(default=1.0, ge=0.0, le=30.0)

    # Database (Phase 16)
    PERSISTENCE_BACKEND: Literal["sql", "json"] = "sql"
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'legal_doc.db').as_posix()}"
    DATABASE_ECHO: bool = False
    DATABASE_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DATABASE_MAX_OVERFLOW: int = Field(default=10, ge=0, le=100)

    # Authentication & Rate Limiting (Phases 18 & 20)
    AUTH_REQUIRED: bool = True
    ALLOW_LOCAL_DEV_AUTH_FALLBACK: bool = False
    JWT_SECRET_KEY: str | None = None
    JWT_ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1, le=10080)
    BCRYPT_ROUNDS: int = Field(default=12, ge=4, le=16)

    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "200/minute"
    RATE_LIMIT_AUTH: str = "20/minute"
    RATE_LIMIT_UPLOAD: str = "30/minute"
    RATE_LIMIT_AI: str = "60/minute"

    def validate_runtime_security(self) -> None:
        """Fail closed in production if authentication, CORS, rate-limiting, or JWT config is insecure."""
        weak_values = {
            "changeme",
            "change-me",
            "secret",
            "dev-secret",
            "test-secret",
            "your-secret-key",
            "replace-with-random-secret",
        }
        if self.APP_ENV == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be False in production.")
            if not self.AUTH_REQUIRED:
                raise ValueError("AUTH_REQUIRED must be True in production.")
            if self.ALLOW_LOCAL_DEV_AUTH_FALLBACK:
                raise ValueError("ALLOW_LOCAL_DEV_AUTH_FALLBACK must be False in production.")
            if not self.RATE_LIMIT_ENABLED:
                raise ValueError("RATE_LIMIT_ENABLED must be True in production.")
            if "*" in self.cors_origins_list or not self.cors_origins_list:
                raise ValueError("CORS_ORIGINS must specify explicit origins (not '*') in production.")
            key = (self.JWT_SECRET_KEY or "").strip()
            weak_substrings = ("changeme", "change-me", "your-secret-key", "replace-with-random")
            if (
                len(key) < 32
                or key.lower() in weak_values
                or any(sub in key.lower() for sub in weak_substrings)
                or len(set(key)) < 8
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be configured with at least 32 high-entropy characters in production."
                )

    @computed_field
    @property
    def max_file_size_bytes(self) -> int:
        """Maximum allowed upload size in bytes."""
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    def resolve_path(self, path: Path) -> Path:
        """Resolve relative paths from project root."""
        if path.is_absolute():
            return path
        return (PROJECT_ROOT / path).resolve()

    def ensure_directories(self) -> None:
        """Create local storage directories if they do not exist."""
        self.resolve_path(self.DATA_DIR).mkdir(parents=True, exist_ok=True)
        self.resolve_path(self.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        self.resolve_path(self.REPORTS_DIR).mkdir(parents=True, exist_ok=True)
        if self.QDRANT_MODE == "local":
            self.resolve_path(self.QDRANT_LOCAL_PATH).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
