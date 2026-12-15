"""Tests for Phase 1 application configuration and baseline FastAPI health routes."""

from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT, Settings, settings
from app.main import app


def test_settings_defaults() -> None:
    assert settings.APP_NAME == "AI Legal Document Analyzer"
    assert settings.ALLOWED_EXTENSIONS == (".pdf", ".docx", ".txt")
    assert settings.max_file_size_bytes == settings.MAX_FILE_SIZE_MB * 1024 * 1024
    assert settings.QDRANT_MODE == "local"
    assert PROJECT_ROOT.exists()


def test_settings_cors_parsing() -> None:
    custom = Settings(CORS_ORIGINS="http://localhost:5173, https://example.com")
    assert custom.cors_origins_list == ["http://localhost:5173", "https://example.com"]


def test_existing_fastapi_health_routes() -> None:
    client = TestClient(app)
    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert home_resp.json()["status"] == "success"

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"
