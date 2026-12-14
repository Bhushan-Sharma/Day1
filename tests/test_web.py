import json
import threading

from starlette.testclient import TestClient

from booking_agent.store import BookingStore
from booking_agent.web import create_app


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        if not block or block.startswith(":"):
            continue
        ev_type = "message"
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_type = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        if data:
            events.append((ev_type, json.loads(data)))
    return events


def test_web_index_and_state():
    app = create_app(store_factory=lambda: BookingStore(":memory:"))
    client = TestClient(app)

    res = client.get("/")
    assert res.status_code == 200
    assert "TablePilot" in res.text

    state = client.get("/api/state?session_id=test1")
    assert state.status_code == 200
    body = state.json()
    assert body["session_id"] == "test1"
    assert "r1" in body["restaurants"]
    assert body["bookings"] == []


def test_web_chat_streams_tool_and_done():
    def fake_agent_factory(state):
        def run(msg):
            state.emit({"type": "tool", "name": "search_availability", "input": {"party_size": 2}})
            return f"Found tables for: {msg}"
        return run

    app = create_app(store_factory=lambda: BookingStore(":memory:"), agent_factory=fake_agent_factory)
    client = TestClient(app)

    res = client.post("/api/chat", json={"session_id": "s1", "message": "Italian for 2"})
    assert res.status_code == 200
    events = _parse_sse(res.text)
    assert [e[0] for e in events] == ["tool", "done"]
    assert events[0][1]["name"] == "search_availability"
    assert events[1][1]["reply"] == "Found tables for: Italian for 2"


def test_web_human_approval_flow():
    def fake_agent_factory(state):
        def run(msg):
            approved = state.request_approval("create_booking", {"hold_id": "h_123", "party_size": 2})
            return "Confirmed!" if approved else "Cancelled by user."
        return run

    app = create_app(store_factory=lambda: BookingStore(":memory:"), agent_factory=fake_agent_factory)
    client = TestClient(app)

    result_holder = {}

    def run_chat():
        with client.stream("POST", "/api/chat", json={"session_id": "s2", "message": "book it"}) as resp:
            collected = []
            for line in resp.iter_lines():
                if line.startswith("data:"):
                    payload = json.loads(line[5:].strip())
                    collected.append(payload)
                    if payload.get("type") == "approval_required":
                        r = client.post("/api/approve", json={
                            "session_id": "s2",
                            "approval_id": payload["approval_id"],
                            "approved": True,
                        })
                        assert r.status_code == 200
            result_holder["events"] = collected

    t = threading.Thread(target=run_chat)
    t.start()
    t.join(timeout=5)
    assert not t.is_alive()

    events = result_holder["events"]
    assert events[0]["type"] == "approval_required"
    assert events[-1]["type"] == "done"
    assert events[-1]["reply"] == "Confirmed!"
