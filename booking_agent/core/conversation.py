"""Conversation Manager: per-session state and message history."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .runtime import RuntimeContext


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]


@dataclass
class ToolResult:
    tool_call_id: str
    name: str
    content: str  # JSON string
    is_error: bool = False


@dataclass
class Message:
    """Provider-neutral message. ``raw`` keeps provider-native content for exact replay
    (e.g. Claude thinking blocks must be passed back unchanged)."""

    role: str  # "user" | "assistant" | "tool"
    text: str = ""
    context: str = ""  # per-turn runtime context attached to user messages
    tool_calls: List[ToolCall] = field(default_factory=list)
    tool_results: List[ToolResult] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PendingBooking:
    """A validated booking awaiting explicit user confirmation."""

    id: str
    environment: str
    payload: Dict[str, Any]  # exact request that will be sent to the backend
    summary: Dict[str, Any]  # what the user was shown
    idempotency_key: str
    prepared_turn: int


@dataclass
class ToolEvent:
    turn: int
    name: str
    arguments: Dict[str, Any]
    ok: bool
    result: Dict[str, Any]


@dataclass
class Session:
    id: str
    runtime: RuntimeContext
    history: List[Message] = field(default_factory=list)
    turn: int = 0
    last_user_message: str = ""
    pending: Optional[PendingBooking] = None
    completed: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # idempotency_key -> booking
    tool_events: List[ToolEvent] = field(default_factory=list)
    last_intent: Optional[Dict[str, Any]] = None
    pending_index: Dict[str, str] = field(default_factory=dict)  # pending id -> idempotency key (committed)
    memory: Dict[str, Any] = field(default_factory=dict)  # tool-verified facts, e.g. verified patients
    client_ui: str = "text"  # "text" (plain chat) or "rich" (client renders option buttons and cards)

    def bookings(self) -> List[Dict[str, Any]]:
        return list(self.completed.values())

    def snapshot(self) -> Dict[str, Any]:
        return {
            "session_id": self.id,
            "environment_type": self.runtime.environment_type,
            "active_environment": self.runtime.active_environment,
            "turn": self.turn,
            "pending_booking": self.pending.summary if self.pending else None,
            "bookings": self.bookings(),
            "last_intent": self.last_intent,
            "client_ui": self.client_ui,
        }


class SessionStore:
    """In-memory session store. Swap for Redis/DB in production."""

    def __init__(self) -> None:
        self._sessions: Dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, environment_type: str, client_ui: str = "text") -> Session:
        if client_ui not in ("text", "rich"):
            raise ValueError("client_ui must be 'text' or 'rich'")
        session = Session(id=uuid.uuid4().hex, runtime=RuntimeContext(environment_type), client_ui=client_ui)
        with self._lock:
            self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> Optional[Session]:
        with self._lock:
            return self._sessions.get(session_id)

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
