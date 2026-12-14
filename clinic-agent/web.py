"""
Interactive web UI server for the Lakeview Family Clinic appointment agent.

    python web.py              # start local UI on http://127.0.0.1:8000
    python web.py --port 8080  # custom port
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

import clinic_backend as clinic
import guardrails
from agent import ClinicAgent, load_env
from guardrails import Guard, Policy, mask_phone, triage

UI_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.html")


def _mask_args(args: dict[str, Any]) -> dict[str, Any]:
    return {
        k: (mask_phone(str(v)) if k == "phone" else v)
        for k, v in args.items()
    }


def _now_label() -> str:
    return datetime.now().strftime("%H:%M:%S")


@dataclass
class ChatSession:
    session_id: str
    guard: Guard
    agent: ClinicAgent
    lock: threading.Lock = field(default_factory=threading.Lock)
    status: str = "idle"  # idle | thinking | awaiting_approval
    messages: list[dict[str, Any]] = field(default_factory=list)
    live_tools: list[dict[str, Any]] = field(default_factory=list)
    pending_approval: dict[str, Any] | None = None
    _approval_event: threading.Event | None = None
    _approval_result: bool = False

    def __post_init__(self) -> None:
        self.messages.append({
            "role": "agent",
            "text": "Hello! I'm the Lakeview Family Clinic appointment desk. I can check open slots, book, reschedule, or cancel appointments. How can I help today?",
            "tools": [],
            "ts": _now_label(),
            "is_emergency": False,
            "is_error": False,
        })

    def approve_gate(self, tool_name: str, args: dict[str, Any]) -> bool:
        """Pause the agent thread until the browser user approves or declines."""
        event = threading.Event()
        approval_id = uuid.uuid4().hex[:10]
        with self.lock:
            self.status = "awaiting_approval"
            self.pending_approval = {
                "id": approval_id,
                "tool": tool_name,
                "args": _mask_args(args),
            }
            self._approval_event = event
            self._approval_result = False

        # Wait up to 5 minutes so a disconnected tab cannot leak a blocked thread forever.
        answered = event.wait(timeout=300)
        with self.lock:
            result = self._approval_result if answered else False
            self.pending_approval = None
            self._approval_event = None
            self.status = "thinking"
        return result

    def resolve_approval(self, approval_id: str, approved: bool) -> bool:
        with self.lock:
            if not self.pending_approval or self.pending_approval["id"] != approval_id:
                return False
            if self._approval_event is None:
                return False
            self._approval_result = bool(approved)
            self._approval_event.set()
            return True

    def on_tool(self, name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
        summary = (
            result.get("message")
            or result.get("reference")
            or (f"{result.get('count')} found" if "count" in result else "")
            or result.get("status")
            or ""
        )
        entry = {
            "tool": name,
            "args": _mask_args(args),
            "ok": bool(result.get("ok", True)),
            "error": result.get("error"),
            "summary": str(summary).strip(),
        }
        with self.lock:
            self.live_tools.append(entry)

    def start_turn(self, user_text: str) -> bool:
        with self.lock:
            if self.status != "idle":
                return False
            self.status = "thinking"
            self.live_tools = []
            self.messages.append({
                "role": "user",
                "text": user_text,
                "ts": _now_label(),
            })

        thread = threading.Thread(target=self._run_turn, args=(user_text,), daemon=True)
        thread.start()
        return True

    def _run_turn(self, user_text: str) -> None:
        is_emergency = triage(user_text) is not None
        is_error = False
        try:
            reply = self.agent.send(user_text)
        except Exception as exc:
            reply = f"Sorry, I hit an error contacting the model: {type(exc).__name__}: {exc}"
            is_error = True

        with self.lock:
            tools_snapshot = list(self.live_tools)
            self.live_tools = []
            self.pending_approval = None
            self._approval_event = None
            self.status = "idle"
            self.messages.append({
                "role": "agent",
                "text": reply,
                "tools": tools_snapshot,
                "ts": _now_label(),
                "is_emergency": is_emergency,
                "is_error": is_error,
            })

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "session_id": self.session_id,
                "status": self.status,
                "messages": list(self.messages),
                "live_tools": list(self.live_tools),
                "pending_approval": self.pending_approval,
            }


class SessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, ChatSession] = {}

    def create(self) -> ChatSession:
        guard = Guard(policy=Policy())
        session_box: dict[str, ChatSession] = {}

        def approve(name: str, args: dict[str, Any]) -> bool:
            return session_box["s"].approve_gate(name, args)

        def on_tool(name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
            session_box["s"].on_tool(name, args, result)

        agent = ClinicAgent(approve=approve, on_tool=on_tool, guard=guard)
        session = ChatSession(session_id=guard.session_id, guard=guard, agent=agent)
        session_box["s"] = session
        with self._lock:
            self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str | None) -> ChatSession | None:
        if not session_id:
            return None
        with self._lock:
            return self._sessions.get(session_id)


def clinic_snapshot(specialty: str | None = None, audit_limit: int = 25) -> dict[str, Any]:
    clinic._ensure_seeded()
    doctors = clinic.find_doctors()["doctors"]
    slots = clinic.find_available_slots(specialty=specialty or None, limit=24)["slots"]

    con = clinic._conn()
    try:
        rows = con.execute(
            """
            SELECT a.reference, a.patient_name, a.phone, a.reason, a.status,
                   s.start_at, d.name AS doctor, d.specialty, d.room
            FROM appointments a
            JOIN slots s ON s.id = a.slot_id
            JOIN doctors d ON d.id = s.doctor_id
            WHERE a.status = 'confirmed'
            ORDER BY s.start_at ASC
            LIMIT 30
            """
        ).fetchall()
    finally:
        con.close()

    bookings = [
        {
            "reference": r["reference"],
            "patient_name": r["patient_name"],
            "phone": mask_phone(r["phone"]),
            "reason": r["reason"] or "",
            "when": clinic._pretty(r["start_at"]),
            "doctor": r["doctor"],
            "specialty": r["specialty"],
            "room": r["room"],
        }
        for r in rows
    ]

    audit: list[dict[str, Any]] = []
    if os.path.exists(guardrails.AUDIT_LOG):
        with open(guardrails.AUDIT_LOG, encoding="utf-8") as fh:
            for line in fh.read().splitlines()[-audit_limit:]:
                try:
                    audit.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        audit.reverse()

    return {
        "doctors": doctors,
        "slots": slots,
        "bookings": bookings,
        "audit": audit,
    }


def make_handler(store: SessionStore):
    class ClinicHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                with open(UI_PATH, "rb") as fh:
                    html = fh.read()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if parsed.path == "/api/state":
                qs = parse_qs(parsed.query)
                sid = (qs.get("session_id") or [None])[0]
                specialty = (qs.get("specialty") or [None])[0]
                session = store.get(sid)
                if session is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "unknown_session"})
                    return
                payload = session.snapshot()
                payload["clinic"] = clinic_snapshot(specialty=specialty)
                self._send_json(HTTPStatus.OK, payload)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_json"})
                return

            if parsed.path == "/api/session":
                session = store.create()
                payload = session.snapshot()
                payload["clinic"] = clinic_snapshot()
                self._send_json(HTTPStatus.OK, payload)
                return

            if parsed.path == "/api/chat":
                session = store.get(body.get("session_id"))
                if session is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "unknown_session"})
                    return
                text = str(body.get("message") or "").strip()
                if not text:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "empty_message"})
                    return
                if not session.start_turn(text):
                    self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "turn_in_progress"})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, **session.snapshot()})
                return

            if parsed.path == "/api/approve":
                session = store.get(body.get("session_id"))
                if session is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "unknown_session"})
                    return
                approval_id = str(body.get("approval_id") or "")
                approved = bool(body.get("approved"))
                if not session.resolve_approval(approval_id, approved):
                    self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "no_matching_approval"})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if parsed.path == "/api/seed":
                clinic.seed(reset=True)
                session = store.create()
                payload = session.snapshot()
                payload["clinic"] = clinic_snapshot()
                self._send_json(HTTPStatus.OK, payload)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

    return ClinicHandler


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    load_env()
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        raise SystemExit("Set GEMINI_API_KEY (or put it in .env) before starting the web UI.")
    clinic._ensure_seeded()
    store = SessionStore()
    server = ThreadingHTTPServer((host, port), make_handler(store))
    print(f"Lakeview Family Clinic UI running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clinic appointment agent web UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    serve(host=args.host, port=args.port)
