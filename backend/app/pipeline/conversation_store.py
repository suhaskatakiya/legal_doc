"""Local file-based conversation and message history store (pre-PostgreSQL)."""

import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.config import settings
from app.generation.models import (
    Citation,
    GeneratedAnswerResponse,
    SupportingEvidenceItem,
)
from app.security.guards import validate_identifier

_FOLLOWUP_RE = re.compile(
    r"\b(it|its|that|this|these|those|they|them|their|there|above|previous|former|latter|same|what about|how about|and how|how long)\b",
    re.IGNORECASE,
)


class ChatMessage(BaseModel):
    """Single message turn inside a legal document conversation."""

    message_id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation] = Field(default_factory=list)
    supporting_evidence: list[SupportingEvidenceItem] = Field(default_factory=list)
    insufficient_evidence: bool = False
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationRecord(BaseModel):
    """Persisted multi-turn conversation scoped strictly to a user."""

    conversation_id: str
    user_id: str
    title: str
    document_ids: list[str] = Field(default_factory=list)
    messages: list[ChatMessage] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def contextualize_followup_query(question: str, messages: list[ChatMessage]) -> str:
    """
    Augment ambiguous follow-up questions with recent user turns for retrieval
    without altering the original user question shown to the LLM.
    """
    clean_q = question.strip()
    if not messages:
        return clean_q

    recent_user_qs = [m.content.strip() for m in messages if m.role == "user" and m.content.strip()]
    if not recent_user_qs:
        return clean_q

    is_short = len(clean_q.split()) <= 7
    has_followup_cue = bool(_FOLLOWUP_RE.search(clean_q))
    if is_short or has_followup_cue:
        prev_q = recent_user_qs[-1]
        if prev_q.lower() != clean_q.lower():
            return f"{prev_q} {clean_q}"
    return clean_q


class ConversationStoreProtocol(Protocol):
    """Repository interface for per-user conversations and message turns (PostgreSQL-ready)."""

    def create_conversation(
        self,
        *,
        user_id: str,
        title: str | None = None,
        document_ids: list[str] | None = None,
    ) -> ConversationRecord: ...

    def get_conversation(
        self, conversation_id: str, *, user_id: str
    ) -> ConversationRecord | None: ...

    def list_conversations(self, *, user_id: str) -> list[ConversationRecord]: ...

    def append_turn(
        self,
        conversation_id: str,
        *,
        user_id: str,
        user_question: str,
        response: GeneratedAnswerResponse,
        document_ids: list[str] | None = None,
    ) -> tuple[ConversationRecord, ChatMessage]: ...

    def update_conversation_title(
        self, conversation_id: str, *, user_id: str, title: str
    ) -> ConversationRecord | None: ...

    def delete_conversation(self, conversation_id: str, *, user_id: str) -> bool: ...


class LocalConversationStore:
    """Thread-safe JSON conversation store enforcing per-user isolation."""

    def __init__(self, *, registry_path: Path | str | None = None) -> None:
        default_path = settings.resolve_path(settings.DATA_DIR) / "conversations_registry.json"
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
    def _record_key(user_id: str, conversation_id: str) -> str:
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_conv = validate_identifier(conversation_id, field_name="conversation_id")
        return f"{safe_user}::{safe_conv}"

    def create_conversation(
        self,
        *,
        user_id: str,
        title: str | None = None,
        document_ids: list[str] | None = None,
    ) -> ConversationRecord:
        """Create a new conversation owned by user_id."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        safe_docs = [
            validate_identifier(doc_id, field_name="document_id")
            for doc_id in (document_ids or [])
        ]
        conv_id = f"conv_{uuid.uuid4().hex[:16]}"
        clean_title = (title or "").strip()[:120] or "New Legal Chat"
        now = datetime.now(timezone.utc)
        record = ConversationRecord(
            conversation_id=conv_id,
            user_id=safe_user,
            title=clean_title,
            document_ids=safe_docs,
            messages=[],
            created_at=now,
            updated_at=now,
        )
        key = self._record_key(safe_user, conv_id)
        with self._lock:
            data = self._read_all_unlocked()
            data[key] = record.model_dump(mode="json")
            self._write_all_unlocked(data)
        return record

    def get_conversation(
        self, conversation_id: str, *, user_id: str
    ) -> ConversationRecord | None:
        """Retrieve a conversation strictly belonging to user_id."""
        key = self._record_key(user_id, conversation_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
        return ConversationRecord.model_validate(raw) if raw else None

    def list_conversations(self, *, user_id: str) -> list[ConversationRecord]:
        """List all conversations owned by user_id ordered by most recently updated."""
        safe_user = validate_identifier(user_id, field_name="user_id")
        prefix = f"{safe_user}::"
        with self._lock:
            data = self._read_all_unlocked()
            items = [
                ConversationRecord.model_validate(val)
                for key, val in data.items()
                if key.startswith(prefix)
            ]
        items.sort(key=lambda c: c.updated_at, reverse=True)
        return items

    def append_turn(
        self,
        conversation_id: str,
        *,
        user_id: str,
        user_question: str,
        response: GeneratedAnswerResponse,
        document_ids: list[str] | None = None,
    ) -> tuple[ConversationRecord, ChatMessage]:
        """Append a user question and grounded assistant reply atomically."""
        key = self._record_key(user_id, conversation_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
            if raw is None:
                raise KeyError(conversation_id)
            conv = ConversationRecord.model_validate(raw)

            now = datetime.now(timezone.utc)
            user_msg = ChatMessage(
                message_id=f"msg_{uuid.uuid4().hex[:12]}",
                role="user",
                content=user_question.strip(),
                created_at=now,
            )
            assistant_msg = ChatMessage(
                message_id=f"msg_{uuid.uuid4().hex[:12]}",
                role="assistant",
                content=response.answer,
                citations=response.citations,
                supporting_evidence=response.supporting_evidence,
                insufficient_evidence=response.insufficient_evidence,
                warnings=response.warnings,
                created_at=datetime.now(timezone.utc),
            )
            conv.messages.extend([user_msg, assistant_msg])
            if conv.title == "New Legal Chat" and user_question.strip():
                q_preview = user_question.strip()
                conv.title = (q_preview[:60] + "...") if len(q_preview) > 60 else q_preview
            if document_ids is not None:
                conv.document_ids = [
                    validate_identifier(d, field_name="document_id") for d in document_ids
                ]
            conv.updated_at = datetime.now(timezone.utc)
            data[key] = conv.model_dump(mode="json")
            self._write_all_unlocked(data)
        return conv, assistant_msg

    def update_conversation_title(
        self, conversation_id: str, *, user_id: str, title: str
    ) -> ConversationRecord | None:
        """Rename a conversation owned by user_id."""
        clean_title = (title or "").strip()[:120]
        if not clean_title:
            raise ValueError("Conversation title cannot be empty.")
        key = self._record_key(user_id, conversation_id)
        with self._lock:
            data = self._read_all_unlocked()
            raw = data.get(key)
            if raw is None:
                return None
            conv = ConversationRecord.model_validate(raw)
            conv.title = clean_title
            conv.updated_at = datetime.now(timezone.utc)
            data[key] = conv.model_dump(mode="json")
            self._write_all_unlocked(data)
        return conv

    def delete_conversation(self, conversation_id: str, *, user_id: str) -> bool:
        """Delete a conversation belonging to user_id."""
        key = self._record_key(user_id, conversation_id)
        with self._lock:
            data = self._read_all_unlocked()
            existed = data.pop(key, None) is not None
            if existed:
                self._write_all_unlocked(data)
        return existed
