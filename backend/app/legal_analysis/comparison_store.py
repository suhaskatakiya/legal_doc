"""Contract comparison persistence interface and local JSON implementation (pre-PostgreSQL)."""

import json
import os
import threading
from pathlib import Path
from typing import Protocol, runtime_checkable

from app.config import settings
from app.legal_analysis.models import ContractComparisonResult
from app.security.guards import validate_identifier


@runtime_checkable
class ComparisonStoreProtocol(Protocol):
    """Repository interface for contract comparisons (PostgreSQL-ready for Phase 16)."""

    def save_comparison(self, comparison: ContractComparisonResult) -> ContractComparisonResult: ...

    def get_comparison(
        self, comparison_id: str, *, user_id: str
    ) -> ContractComparisonResult | None: ...

    def list_comparisons(self, *, user_id: str) -> list[ContractComparisonResult]: ...

    def delete_comparison(self, comparison_id: str, *, user_id: str) -> bool: ...


class LocalComparisonStore:
    """Thread-safe JSON store for per-user contract comparisons."""

    def __init__(self, *, registry_path: Path | str | None = None) -> None:
        default_path = settings.resolve_path(settings.DATA_DIR) / "comparisons_registry.json"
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
    def _record_key(user_id: str, comparison_id: str) -> str:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_cmp = validate_identifier(comparison_id, field_name="comparison_id")
        return f"{safe_user}::{safe_cmp}"

    def save_comparison(self, comparison: ContractComparisonResult) -> ContractComparisonResult:
        """Persist a ContractComparisonResult scoped to user_id."""
        key = self._record_key(comparison.user_id, comparison.comparison_id)
        with self._lock:
            data = self._read_all_unlocked()
            data[key] = comparison.model_dump(mode="json")
            self._write_all_unlocked(data)
        return comparison

    def get_comparison(
        self, comparison_id: str, *, user_id: str
    ) -> ContractComparisonResult | None:
        """Retrieve a comparison belonging strictly to user_id."""
        key = self._record_key(user_id, comparison_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
        return ContractComparisonResult.model_validate(raw) if raw else None

    def list_comparisons(self, *, user_id: str) -> list[ContractComparisonResult]:
        """List all comparisons owned by user_id, newest first."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        prefix = f"{safe_user}::"
        with self._lock:
            data = self._read_all_unlocked()
            items = [
                ContractComparisonResult.model_validate(val)
                for key, val in data.items()
                if key.startswith(prefix)
            ]
        items.sort(key=lambda c: c.created_at, reverse=True)
        return items

    def delete_comparison(self, comparison_id: str, *, user_id: str) -> bool:
        """Delete a comparison belonging strictly to user_id."""
        key = self._record_key(user_id, comparison_id)
        with self._lock:
            data = self._read_all_unlocked()
            existed = data.pop(key, None) is not None
            if existed:
                self._write_all_unlocked(data)
        return existed
