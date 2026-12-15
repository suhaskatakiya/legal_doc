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
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Storage & Ingestion
    DATA_DIR: Path = Field(default=BACKEND_DIR / "data")
    UPLOAD_DIR: Path = Field(default=BACKEND_DIR / "data" / "uploads")
    MAX_FILE_SIZE_MB: int = Field(default=25, ge=1, le=200)
    ALLOWED_EXTENSIONS: tuple[str, ...] = (".pdf", ".docx", ".txt")
    SCANNED_PDF_MIN_CHARS_PER_PAGE: int = Field(default=30, ge=0)

    # Chunking
    CHUNK_SIZE: int = Field(default=1000, ge=100)
    CHUNK_OVERLAP: int = Field(default=200, ge=0)

    # Embeddings & Reranking
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Vector Database (Qdrant)
    QDRANT_MODE: Literal["local", "server"] = "local"
    QDRANT_LOCAL_PATH: Path = Field(default=BACKEND_DIR / "data" / "qdrant")
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION: str = "legal_documents"

    # Gemini API
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Database
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'legal_doc.db').as_posix()}"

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
        if self.QDRANT_MODE == "local":
            self.resolve_path(self.QDRANT_LOCAL_PATH).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
