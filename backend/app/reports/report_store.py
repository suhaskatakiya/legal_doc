"""Report persistence interface and local JSON/file implementation (pre-PostgreSQL)."""

import json
import os
import threading
from pathlib import Path
from typing import Protocol, runtime_checkable

from app.config import settings
from app.reports.exceptions import ReportNotFoundError
from app.reports.models import ReportRecord
from app.security.guards import safe_join_directory, validate_identifier, validate_path_within


@runtime_checkable
class ReportStoreProtocol(Protocol):
    """Repository interface for generated PDF reports (PostgreSQL-ready for Phase 16)."""

    def save_report_bytes(
        self,
        *,
        user_id: str,
        report_id: str,
        document_id: str,
        source_filename: str,
        report_filename: str,
        pdf_bytes: bytes,
        report_type: str = "document_analysis",
        comparison_id: str | None = None,
    ) -> ReportRecord: ...

    def get_report(self, report_id: str, *, user_id: str) -> ReportRecord | None: ...

    def list_reports(self, *, user_id: str) -> list[ReportRecord]: ...

    def get_download_path(self, report_id: str, *, user_id: str) -> tuple[ReportRecord, Path]: ...

    def delete_report(self, report_id: str, *, user_id: str) -> bool: ...

    def delete_reports_for_document(self, document_id: str, *, user_id: str) -> int: ...


class LocalReportStore:
    """Thread-safe local PDF file store and JSON metadata registry scoped by user_id."""

    def __init__(
        self,
        *,
        reports_dir: Path | str | None = None,
        registry_path: Path | str | None = None,
    ) -> None:
        self.reports_dir = (
            settings.resolve_path(Path(reports_dir))
            if reports_dir is not None
            else settings.resolve_path(settings.REPORTS_DIR)
        )
        default_reg = settings.resolve_path(settings.DATA_DIR) / "reports_registry.json"
        self.registry_path = (
            settings.resolve_path(Path(registry_path))
            if registry_path is not None
            else default_reg
        )
        self._lock = threading.Lock()
        self.reports_dir.mkdir(parents=True, exist_ok=True)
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
    def _record_key(user_id: str, report_id: str) -> str:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_rep = validate_identifier(report_id, field_name="report_id")
        return f"{safe_user}::{safe_rep}"

    def save_report_bytes(
        self,
        *,
        user_id: str,
        report_id: str,
        document_id: str,
        source_filename: str,
        report_filename: str,
        pdf_bytes: bytes,
        report_type: str = "document_analysis",
        comparison_id: str | None = None,
    ) -> ReportRecord:
        """Persist generated PDF bytes safely inside REPORTS_DIR/user_id and record metadata."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        safe_rep = validate_identifier(report_id, field_name="report_id")

        user_dir = (self.reports_dir / safe_user).resolve()
        user_dir.mkdir(parents=True, exist_ok=True)
        target_path = safe_join_directory(user_dir, report_filename)
        target_path.write_bytes(pdf_bytes)

        record = ReportRecord(
            report_id=safe_rep,
            user_id=safe_user,
            document_id=safe_doc,
            filename=source_filename,
            report_filename=target_path.name,
            stored_path=str(target_path),
            file_size_bytes=len(pdf_bytes),
            report_type=report_type,  # type: ignore[arg-type]
            comparison_id=comparison_id,
        )
        key = self._record_key(safe_user, safe_rep)
        with self._lock:
            data = self._read_all_unlocked()
            data[key] = record.model_dump(mode="json")
            self._write_all_unlocked(data)
        return record

    def get_report(self, report_id: str, *, user_id: str) -> ReportRecord | None:
        """Fetch a ReportRecord strictly owned by user_id."""
        key = self._record_key(user_id, report_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
        return ReportRecord.model_validate(raw) if raw else None

    def list_reports(self, *, user_id: str) -> list[ReportRecord]:
        """List all reports owned by user_id, newest first."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        prefix = f"{safe_user}::"
        with self._lock:
            data = self._read_all_unlocked()
            items = [
                ReportRecord.model_validate(val)
                for key, val in data.items()
                if key.startswith(prefix)
            ]
        items.sort(key=lambda r: r.created_at, reverse=True)
        return items

    def get_download_path(self, report_id: str, *, user_id: str) -> tuple[ReportRecord, Path]:
        """Validate ownership and path containment before returning the downloadable PDF path."""
        record = self.get_report(report_id, user_id=user_id)
        if record is None:
            raise ReportNotFoundError(f"Report '{report_id}' was not found.")

        safe_path = validate_path_within(record.stored_path, allowed_root=self.reports_dir)
        if not safe_path.exists() or not safe_path.is_file():
            raise ReportNotFoundError(f"PDF file for report '{report_id}' is unavailable.")
        return record, safe_path

    def _remove_file_safely(self, stored_path: str) -> None:
        path = Path(stored_path)
        if not path.exists():
            return
        validated = validate_path_within(path, allowed_root=self.reports_dir)
        if validated.is_file():
            validated.unlink(missing_ok=True)

    def delete_report(self, report_id: str, *, user_id: str) -> bool:
        """Delete a user's report file and metadata entry."""
        key = self._record_key(user_id, report_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.pop(key, None)
            if raw is not None:
                self._write_all_unlocked(data)
        if raw is None:
            return False
        record = ReportRecord.model_validate(raw)
        self._remove_file_safely(record.stored_path)
        return True

    def delete_reports_for_document(self, document_id: str, *, user_id: str) -> int:
        """Delete all reports generated for a user's document."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_doc = validate_identifier(document_id, field_name="document_id")
        prefix = f"{safe_user}::"
        removed_records: list[ReportRecord] = []

        with self._lock:
            data = self._read_all_unlocked()
            keys_to_drop = []
            for key, val in data.items():
                if key.startswith(prefix) and isinstance(val, dict) and val.get("document_id") == safe_doc:
                    keys_to_drop.append(key)
                    removed_records.append(ReportRecord.model_validate(val))
            for key in keys_to_drop:
                data.pop(key, None)
            if keys_to_drop:
                self._write_all_unlocked(data)

        for rec in removed_records:
            self._remove_file_safely(rec.stored_path)
        return len(removed_records)
