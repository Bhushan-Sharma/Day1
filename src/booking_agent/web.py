"""Web UI server for the booking agent with SSE streaming and human-in-the-loop approval."""
from __future__ import annotations

import asyncio
import json
import os
import queue
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import uvicorn
from dotenv import load_dotenv
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Route
from strands.hooks import BeforeToolCallEvent, HookProvider, HookRegistry

from .agent import PROVIDERS, build_agent
from .store import RESTAURANTS, BookingStore

STATIC_DIR = Path(__file__).parent / "static"


class _ToolEventHook(HookProvider):
    """Forwards tool invocations for the active turn to the SSE event queue."""

    def __init__(self, emit: Callable[[dict[str, Any]], None]):
        self._emit = emit

    def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
        registry.add_callback(BeforeToolCallEvent, self.on_tool)

    def on_tool(self, event: BeforeToolCallEvent) -> None:
        self._emit({
            "type": "tool",
            "name": event.tool_use["name"],
            "input": event.tool_use.get("input", {}),
        })


@dataclass
class SessionState:
    session_id: str
    customer_id: str
    store: BookingStore
    agent: Any = None
    active_queue: queue.Queue | None = None
    pending_approvals: dict[str, tuple[threading.Event, dict[str, bool]]] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def emit(self, event: dict[str, Any]) -> None:
        if self.active_queue is not None:
            self.active_queue.put(event)

    def request_approval(self, tool_name: str, args: dict) -> bool:
        approval_id = "apr_" + uuid.uuid4().hex[:8]
        ev = threading.Event()
        holder: dict[str, bool] = {"approved": False}
        self.pending_approvals[approval_id] = (ev, holder)
        self.emit({
            "type": "approval_required",
            "approval_id": approval_id,
            "tool": tool_name,
            "args": args,
        })
        ev.wait(timeout=180)
        self.pending_approvals.pop(approval_id, None)
        return holder["approved"]


def _format_sse(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


def create_app(
    store_factory: Callable[[], BookingStore] | None = None,
    agent_factory: Callable[[SessionState], Any] | None = None,
) -> Starlette:
    """Create the Starlette web application."""
    sessions: dict[str, SessionState] = {}
    shared_store = store_factory() if store_factory else BookingStore(os.getenv("BOOKING_DB", "bookings.db"))

    def get_session(session_id: str) -> SessionState:
        if session_id not in sessions:
            sessions[session_id] = SessionState(
                session_id=session_id,
                customer_id=f"web-{session_id[:8]}",
                store=shared_store,
            )
        return sessions[session_id]

    def ensure_agent(state: SessionState) -> Any:
        if state.agent is None:
            if agent_factory:
                state.agent = agent_factory(state)
            else:
                state.agent = build_agent(
                    customer_id=state.customer_id,
                    store=state.store,
                    approver=state.request_approval,
                    callback_handler=lambda **kwargs: None,
                    extra_hooks=[_ToolEventHook(state.emit)],
                )
        return state.agent

    async def index(request: Request) -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    async def get_state(request: Request) -> JSONResponse:
        session_id = request.query_params.get("session_id") or "default"
        state = get_session(session_id)
        provider = os.getenv("LLM_PROVIDER", "groq").lower()
        default_model = PROVIDERS.get(provider, ("", "unknown", None))[1]
        model_id = os.getenv("LLM_MODEL") or default_model
        return JSONResponse({
            "session_id": session_id,
            "provider": provider,
            "model": model_id,
            "restaurants": RESTAURANTS,
            "bookings": state.store.list_bookings(state.customer_id),
        })

    async def chat(request: Request) -> StreamingResponse:
        body = await request.json()
        session_id = (body.get("session_id") or "default").strip()
        message = (body.get("message") or "").strip()
        if not message:
            return JSONResponse({"error": "Message is required."}, status_code=400)

        state = get_session(session_id)
        ev_queue: queue.Queue = queue.Queue()

        def worker() -> None:
            with state.lock:
                state.active_queue = ev_queue
                try:
                    agent = ensure_agent(state)
                    result = agent(message)
                    ev_queue.put({
                        "type": "done",
                        "reply": str(result),
                        "bookings": state.store.list_bookings(state.customer_id),
                    })
                except Exception as exc:
                    ev_queue.put({"type": "error", "message": str(exc)})
                finally:
                    state.active_queue = None
                    ev_queue.put({"type": "_end"})

        threading.Thread(target=worker, daemon=True).start()

        async def event_stream():
            while True:
                try:
                    item = await asyncio.to_thread(ev_queue.get, True, 15.0)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    continue
                if item.get("type") == "_end":
                    break
                yield _format_sse(item["type"], item)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    async def approve(request: Request) -> JSONResponse:
        body = await request.json()
        session_id = (body.get("session_id") or "default").strip()
        approval_id = body.get("approval_id", "")
        approved = bool(body.get("approved", False))
        state = sessions.get(session_id)
        if not state or approval_id not in state.pending_approvals:
            return JSONResponse({"ok": False, "error": "Approval request not found."}, status_code=404)
        ev, holder = state.pending_approvals[approval_id]
        holder["approved"] = approved
        ev.set()
        return JSONResponse({"ok": True, "approved": approved})

    async def reset(request: Request) -> JSONResponse:
        body = await request.json()
        session_id = (body.get("session_id") or "default").strip()
        sessions.pop(session_id, None)
        return JSONResponse({"ok": True})

    return Starlette(
        routes=[
            Route("/", index, methods=["GET"]),
            Route("/api/state", get_state, methods=["GET"]),
            Route("/api/chat", chat, methods=["POST"]),
            Route("/api/approve", approve, methods=["POST"]),
            Route("/api/reset", reset, methods=["POST"]),
        ]
    )


def main() -> None:
    load_dotenv()
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    print(f"Booking Agent UI running at http://{host}:{port}")
    uvicorn.run(create_app(), host=host, port=port)


if __name__ == "__main__":
    main()
