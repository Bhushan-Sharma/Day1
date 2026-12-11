from fastapi.testclient import TestClient

from app.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_chat_calculator():
    with TestClient(app) as client:
        response = client.post(
            "/api/chat",
            headers={"X-User-ID": "test-user"},
            json={"message": "Calculate 250 multiplied by 40"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["tool"] == "calculator"
        assert data["tool_output"]["result"] == 10000
