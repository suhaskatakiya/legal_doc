"""Security utilities for path validation, secret masking, and access-identifier checks."""

import logging
import re
from pathlib import Path

from app.config import PROJECT_ROOT

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9._:-]{1,128}$")

_SECRET_PATTERNS = (
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(?i)(gemini_api_key|api_key|password|secret|token)\s*[:=]\s*([^\s,;\"']+)"),
    re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9\-._~+/]+=*)"),
)

_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions"),
    re.compile(r"(?i)disregard\s+(your|the)\s+(system|developer)\s+(prompt|instructions)"),
    re.compile(r"(?i)you\s+are\s+now\s+(a|an)\s+"),
    re.compile(r"(?i)reveal\s+(your\s+)?(system\s+prompt|api\s+key|secrets?)"),
)


class SecurityValidationError(ValueError):
    """Raised when input fails a security validation rule."""


class PathTraversalError(SecurityValidationError):
    """Raised when a path escapes its permitted root directory."""


def validate_identifier(value: str, *, field_name: str = "identifier") -> str:
    """Validate user_id / document_id format to prevent empty or malformed filter identifiers."""
    if not isinstance(value, str) or not value.strip():
        raise SecurityValidationError(f"{field_name} must be a non-empty string.")
    cleaned = value.strip()
    if not _SAFE_ID_RE.match(cleaned):
        raise SecurityValidationError(
            f"Invalid {field_name} format. Only alphanumeric and . _ : - characters (1-128 chars) are allowed."
        )
    return cleaned


def sanitize_filename(filename: str) -> str:
    """Strip directory components and dangerous characters from an uploaded filename."""
    if not filename or "\x00" in filename:
        raise SecurityValidationError("Invalid filename.")

    # Reject Windows/POSIX path separators explicitly before taking basename
    base = filename.replace("\\", "/").split("/")[-1].strip()
    if not base or base in {".", ".."}:
        raise SecurityValidationError("Invalid filename.")

    sanitized = re.sub(r"[^a-zA-Z0-9._\- ]+", "_", base).strip(" .")
    if not sanitized or sanitized in {".", ".."}:
        raise SecurityValidationError("Filename contains no valid characters.")
    return sanitized[:200]


def safe_join_directory(base_dir: Path, filename: str) -> Path:
    """Safely join a sanitized filename onto base_dir, preventing path traversal."""
    base_resolved = base_dir.resolve()
    safe_name = sanitize_filename(filename)
    candidate = (base_resolved / safe_name).resolve()

    if not candidate.is_relative_to(base_resolved) or candidate == base_resolved:
        raise PathTraversalError(f"Path traversal attempt detected for '{filename}'.")
    return candidate


def validate_path_within(target_path: str | Path, allowed_root: Path | None = None) -> Path:
    """Ensure target_path resolves strictly inside allowed_root (defaults to PROJECT_ROOT)."""
    if isinstance(target_path, str) and "\x00" in target_path:
        raise SecurityValidationError("Null byte detected in path.")
    root = (allowed_root or PROJECT_ROOT).resolve()
    resolved = Path(target_path).resolve()
    if not resolved.is_relative_to(root):
        raise PathTraversalError(f"Access outside allowed directory '{root}' is forbidden.")
    return resolved


def redact_secrets(message: str) -> str:
    """Mask API keys, bearer tokens, and secrets before writing to logs or error messages."""
    masked = message
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 1:
            masked = pattern.sub("[REDACTED_SECRET]", masked)
        else:
            masked = pattern.sub(r"\1=[REDACTED]", masked)
    return masked


def sanitize_for_log(text: str, *, max_length: int = 80) -> str:
    """Redact secrets and truncate potentially sensitive document content for logging."""
    if not text:
        return ""
    safe = redact_secrets(text).replace("\r", " ").replace("\n", " ")
    if len(safe) > max_length:
        return f"{safe[:max_length]}...[truncated:{len(safe)} chars]"
    return safe


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Identify suspicious instruction-override patterns inside untrusted document text."""
    if not text:
        return []
    matches: list[str] = []
    for pattern in _PROMPT_INJECTION_PATTERNS:
        found = pattern.search(text)
        if found:
            matches.append(found.group(0))
    return matches


class SecretMaskingFilter(logging.Filter):
    """Logging filter that redacts secrets and tokens from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg) if isinstance(arg, str) else arg for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True
