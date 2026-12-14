from fastapi.testclient import TestClient

from booking_agent.app.server import create_app
from booking_agent.config import Settings
from booking_agent.factory import build_container
from booking_agent.llm.scripted import ScriptedLLM, call, say


def test_http_api_roundtrip(clock):
    llm = ScriptedLLM([call("get_clinic_appointment_types"), say("We offer 5 appointment types.")])
    container = build_container(Settings(llm_provider="scripted"), llm=llm, clock=clock)
    with TestClient(create_app(container)) as client:
        created = client.post("/api/sessions", json={"environment_type": "clinic"}).json()
        assert created["active_environment"] == "clinic"
        res = client.post("/api/chat", json={"session_id": created["session_id"], "message": "What types are there?"}).json()
        assert res["reply"] == "We offer 5 appointment types."
        assert res["tool_calls"][0]["ok"] is True
        # mock backend is mounted for inspection
        assert client.get("/mock/clinic/health").json()["service"] == "clinic-mock"
        assert client.post("/api/sessions", json={"environment_type": "hotel"}).status_code == 422
        assert client.get("/").status_code == 200
        mobile = client.get("/m")
        assert mobile.status_code == 200 and "/static/mobile.js" in mobile.text
        for asset in ("/static/mobile.js", "/static/mobile.css", "/static/icon.svg"):
            assert client.get(asset).status_code == 200, asset
        assert client.get("/manifest.webmanifest").json()["start_url"] == "/m"
        rich = client.post("/api/sessions", json={"environment_type": "flourish", "client_ui": "rich"}).json()
        assert rich["client_ui"] == "rich"
        assert client.post("/api/sessions", json={"environment_type": "clinic", "client_ui": "fancy"}).status_code == 422


async def test_rich_client_gets_brevity_hint(container, llm):
    llm.add(say("Hi"), say("Hi"))
    plain = container.sessions.create("clinic")
    rich = container.sessions.create("clinic", client_ui="rich")
    await container.agent.handle_message(plain, "hello")
    await container.agent.handle_message(rich, "hello")
    assert "client_ui: rich" not in plain.history[0].context
    assert "client_ui: rich" in rich.history[0].context
