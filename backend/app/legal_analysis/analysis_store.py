"""Local file-based persistence for clause extraction and risk analysis results."""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, runtime_checkable

from app.config import settings
from app.legal_analysis.models import (
    ClauseExtractionResult,
    DocumentAnalysisBundle,
    RiskAnalysisResult,
)
from app.security.guards import validate_identifier


@runtime_checkable
class AnalysisStoreProtocol(Protocol):
    """Repository interface for per-user clause extraction & risk analysis results."""

    def get_bundle(self, document_id: str, *, user_id: str) -> DocumentAnalysisBundle | None: ...

    def save_clause_extraction(
        self,
        *,
        user_id: str,
        document_id: str,
        filename: str,
        result: ClauseExtractionResult,
        create_new_version: bool = False,
    ) -> DocumentAnalysisBundle: ...

    def save_risk_analysis(
        self,
        *,
        user_id: str,
        document_id: str,
        filename: str,
        result: RiskAnalysisResult,
        create_new_version: bool = False,
    ) -> DocumentAnalysisBundle: ...

    def delete_bundle(self, document_id: str, *, user_id: str) -> bool: ...


class LocalAnalysisStore:
    """Thread-safe JSON persistence for per-user document analysis bundles (pre-PostgreSQL)."""

    def __init__(self, *, registry_path: Path | str | None = None) -> None:
        default_path = settings.resolve_path(settings.DATA_DIR) / "analysis_registry.json"
        self.registry_path = (
            settings.resolve_path(Path(registry_path))
            if registry_path is not None
            else default_path
        )
        self._lock = threading.Lock()
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)

    def _read_all_unlocked(self) -> dict[str, dict]:
        if not self.registry_path.exists():
            return {}
        raw = self.registry_path.read_text(encoding="utf-8")
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}

    def _write_all_unlocked(self, data: dict[str, dict]) -> None:
        tmp_path = self.registry_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        os.replace(tmp_path, self.registry_path)

    @staticmethod
    def _record_key(user_id: str, document_id: str) -> str:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        return f"{safe_user}::{safe_doc}"

    def get_bundle(self, document_id: str, *, user_id: str) -> DocumentAnalysisBundle | None:
        """Retrieve stored analysis results strictly belonging to user_id."""
        key = self._record_key(user_id, document_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
        return DocumentAnalysisBundle.model_validate(raw) if raw else None

    def save_clause_extraction(
        self,
        *,
        user_id: str,
        document_id: str,
        filename: str,
        result: ClauseExtractionResult,
        create_new_version: bool = False,
    ) -> DocumentAnalysisBundle:
        """Save or update clause extraction results for (user_id, document_id)."""
        key = self._record_key(user_id, document_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
            bundle = (
                DocumentAnalysisBundle.model_validate(raw)
                if raw
                else DocumentAnalysisBundle(
                    document_id=document_id,
                    user_id=user_id,
                    filename=filename,
                )
            )
            bundle.filename = filename
            bundle.clause_extraction = result
            bundle.updated_at = datetime.now(timezone.utc)
            data[key] = bundle.model_dump(mode="json")
            self._write_all_unlocked(data)
        return bundle

    def save_risk_analysis(
        self,
        *,
        user_id: str,
        document_id: str,
        filename: str,
        result: RiskAnalysisResult,
        create_new_version: bool = False,
    ) -> DocumentAnalysisBundle:
        """Save or update risk analysis results for (user_id, document_id)."""
        key = self._record_key(user_id, document_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
            bundle = (
                DocumentAnalysisBundle.model_validate(raw)
                if raw
                else DocumentAnalysisBundle(
                    document_id=document_id,
                    user_id=user_id,
                    filename=filename,
                )
            )
            bundle.filename = filename
            bundle.risk_analysis = result
            bundle.updated_at = datetime.now(timezone.utc)
            data[key] = bundle.model_dump(mode="json")
            self._write_all_unlocked(data)
        return bundle

    def delete_bundle(self, document_id: str, *, user_id: str) -> bool:
        """Delete stored analysis results for (user_id, document_id)."""
        key = self._record_key(user_id, document_id)
        with self._lock:
            data = self._read_all_unlocked()
            existed = data.pop(key, None) is not None
            if existed:
                self._write_all_unlocked(data)
        return existed
