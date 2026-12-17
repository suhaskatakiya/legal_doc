"""Local file-based document storage and metadata registry (pre-PostgreSQL persistence)."""

from datetime import datetime, timezone
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Protocol, runtime_checkable

from app.config import settings
from app.pipeline.models import DocumentRecord, ProcessingJobRecord
from app.security.guards import (
    redact_secrets,
    safe_join_directory,
    validate_identifier,
    validate_path_within,
)


@runtime_checkable
class DocumentStoreProtocol(Protocol):
    """Repository interface for document metadata & managed files (PostgreSQL-ready)."""

    upload_dir: Path

    def allocate_upload_path(self, user_id: str, filename: str, *, prefix: str = "") -> Path: ...

    def remove_file_safely(self, file_path: str | Path) -> None: ...

    def save_record(self, record: DocumentRecord) -> DocumentRecord: ...

    def get_record(self, document_id: str, *, user_id: str) -> DocumentRecord | None: ...

    def list_records(self, *, user_id: str) -> list[DocumentRecord]: ...

    def delete_record(self, document_id: str, *, user_id: str) -> DocumentRecord | None: ...


@runtime_checkable
class ProcessingJobStoreProtocol(Protocol):
    """Repository interface for upload processing jobs."""

    def create_job(self, *, user_id: str, filename: str) -> ProcessingJobRecord: ...

    def update_job(
        self,
        job_id: str,
        *,
        user_id: str,
        status: str | None = None,
        stage: str | None = None,
        progress_percent: int | None = None,
        document_id: str | None = None,
        error_message: str | None = None,
    ) -> ProcessingJobRecord: ...

    def get_job(self, job_id: str, *, user_id: str) -> ProcessingJobRecord | None: ...

    def list_jobs(self, *, user_id: str) -> list[ProcessingJobRecord]: ...


class LocalDocumentStore:
    """Thread-safe JSON metadata registry and upload file manager scoped by user_id."""

    def __init__(
        self,
        *,
        upload_dir: Path | str | None = None,
        registry_path: Path | str | None = None,
    ) -> None:
        self.upload_dir = (
            settings.resolve_path(Path(upload_dir))
            if upload_dir is not None
            else settings.resolve_path(settings.UPLOAD_DIR)
        )
        default_registry = settings.resolve_path(settings.DATA_DIR) / "documents_registry.json"
        self.registry_path = (
            settings.resolve_path(Path(registry_path))
            if registry_path is not None
            else default_registry
        )
        self._lock = threading.Lock()
        self.upload_dir.mkdir(parents=True, exist_ok=True)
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

    def allocate_upload_path(self, user_id: str, filename: str, *, prefix: str = "") -> Path:
        """Safely resolve a file path inside UPLOAD_DIR/user_id preventing path traversal."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        user_dir = (self.upload_dir / safe_user).resolve()
        user_dir.mkdir(parents=True, exist_ok=True)
        target_name = f"{prefix}_{filename}" if prefix else filename
        return safe_join_directory(user_dir, target_name)

    def remove_file_safely(self, file_path: str | Path) -> None:
        """Remove a stored upload file only if it resides inside upload_dir."""
        path = Path(file_path)
        if not path.exists():
            return
        validated = validate_path_within(path, allowed_root=self.upload_dir)
        if validated.is_file():
            validated.unlink(missing_ok=True)

    def save_record(self, record: DocumentRecord) -> DocumentRecord:
        """Persist or update a DocumentRecord atomically."""
        key = self._record_key(record.user_id, record.document_id)
        with self._lock:
            data = self._read_all_unlocked()
            data[key] = record.model_dump(mode="json")
            self._write_all_unlocked(data)
        return record

    def get_record(self, document_id: str, *, user_id: str) -> DocumentRecord | None:
        """Fetch a DocumentRecord strictly belonging to user_id."""
        key = self._record_key(user_id, document_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
        return DocumentRecord.model_validate(raw) if raw else None

    def list_records(self, *, user_id: str) -> list[DocumentRecord]:
        """List all DocumentRecords strictly belonging to user_id, newest first."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        prefix = f"{safe_user}::"
        with self._lock:
            data = self._read_all_unlocked()
            records = [
                DocumentRecord.model_validate(val)
                for key, val in data.items()
                if key.startswith(prefix)
            ]
        records.sort(key=lambda r: r.created_at, reverse=True)
        return records

    def delete_record(self, document_id: str, *, user_id: str) -> DocumentRecord | None:
        """Delete a DocumentRecord belonging to user_id and return it if it existed."""
        key = self._record_key(user_id, document_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.pop(key, None)
            if raw is not None:
                self._write_all_unlocked(data)
        return DocumentRecord.model_validate(raw) if raw else None


class LocalProcessingJobStore:
    """In-memory/thread-safe fallback processing job tracker when JSON persistence is selected."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, ProcessingJobRecord] = {}

    @staticmethod
    def _key(user_id: str, job_id: str) -> str:
        return f"{validate_identifier(user_id, field_name='user_id')}::{validate_identifier(job_id, field_name='job_id')}"

    def create_job(self, *, user_id: str, filename: str) -> ProcessingJobRecord:
        safe_user = validate_identifier(user_id, field_name="user_id")
        now = datetime.now(timezone.utc)
        job = ProcessingJobRecord(
            job_id=f"job_{uuid.uuid4().hex[:16]}",
            user_id=safe_user,
            filename=filename,
            status="processing",
            stage="validating",
            progress_percent=10,
            created_at=now,
            started_at=now,
        )
        with self._lock:
            self._jobs[self._key(safe_user, job.job_id)] = job
        return job

    def update_job(
        self,
        job_id: str,
        *,
        user_id: str,
        status: str | None = None,
        stage: str | None = None,
        progress_percent: int | None = None,
        document_id: str | None = None,
        error_message: str | None = None,
    ) -> ProcessingJobRecord:
        key = self._key(user_id, job_id)
        with self._lock:
            existing = self._jobs[key]
            updates: dict[str, object] = {}
            if status is not None:
                updates["status"] = status
                if status in {"completed", "failed"}:
                    updates["completed_at"] = datetime.now(timezone.utc)
            if stage is not None:
                updates["stage"] = stage
            if progress_percent is not None:
                updates["progress_percent"] = max(0, min(100, progress_percent))
            if document_id is not None:
                updates["document_id"] = document_id
            if error_message is not None:
                updates["error_message"] = redact_secrets(error_message)[:500]
            updated = existing.model_copy(update=updates)
            self._jobs[key] = updated
            return updated

    def get_job(self, job_id: str, *, user_id: str) -> ProcessingJobRecord | None:
        key = self._key(user_id, job_id)
        with self._lock:
            return self._jobs.get(key)

    def list_jobs(self, *, user_id: str) -> list[ProcessingJobRecord]:
        safe_user = validate_identifier(user_id, field_name="user_id")
        prefix = f"{safe_user}::"
        with self._lock:
            items = [v for k, v in self._jobs.items() if k.startswith(prefix)]
        items.sort(key=lambda j: j.created_at, reverse=True)
        return items
