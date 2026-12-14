from httpx import AsyncClient

from app.core.config import get_settings


async def test_new_browser_gets_guest_and_httponly_cookie(client: AsyncClient):
    resp = await client.post("/api/v1/session", json={"timezone": "Asia/Kolkata"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["created"] is True
    assert body["user"]["timezone"] == "Asia/Kolkata"
    cookie = resp.headers["set-cookie"].lower()
    assert "uap_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie


async def test_existing_session_is_resumed(client: AsyncClient, guest: dict):
    resp = await client.post("/api/v1/session", json={})
    assert resp.status_code == 200
    assert resp.json() == {"user": guest["user"], "created": False}


async def test_invalid_cookie_creates_new_guest(client: AsyncClient, guest: dict):
    client.cookies.clear()
    resp = await client.post("/api/v1/session", headers={"Cookie": "uap_session=forged"})
    assert resp.status_code == 201
    assert resp.json()["user"]["id"] != guest["user"]["id"]


async def test_endpoints_require_session(client: AsyncClient):
    resp = await client.get("/api/v1/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == "session_required"
    assert (await client.get("/api/v1/conversations")).status_code == 401


async def test_update_profile(client: AsyncClient, guest: dict):
    resp = await client.patch("/api/v1/me", json={"name": "Asha", "timezone": "America/New_York"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Asha"
    bad = await client.patch("/api/v1/me", json={"timezone": "Mars/Base"})
    assert bad.status_code == 422


async def test_end_session(client: AsyncClient, guest: dict):
    assert (await client.delete("/api/v1/session")).status_code == 204
    assert (await client.get("/api/v1/me")).status_code == 401


async def test_cross_site_write_blocked(client: AsyncClient, guest: dict):
    resp = await client.post(
        "/api/v1/conversations", json={}, headers={"Origin": "https://evil.example"}
    )
    assert resp.status_code == 403
    ok = await client.post(
        "/api/v1/conversations", json={}, headers={"Origin": "http://localhost:5173"}
    )
    assert ok.status_code == 201


async def test_new_sessions_rate_limited_per_ip(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_sessions_per_ip_per_hour", 2)
    for _ in range(2):
        client.cookies.clear()
        assert (await client.post("/api/v1/session")).status_code == 201
    client.cookies.clear()
    resp = await client.post("/api/v1/session")
    assert resp.status_code == 429
    assert int(resp.headers["retry-after"]) > 0


async def test_legacy_and_invalid_timezones_never_block_session(client: AsyncClient):
    resp = await client.post("/api/v1/session", json={"timezone": "Asia/Calcutta"})
    assert resp.status_code == 201
    assert resp.json()["user"]["timezone"] == "Asia/Calcutta"
    client.cookies.clear()
    resp = await client.post("/api/v1/session", json={"timezone": "Not/AZone"})
    assert resp.status_code == 201
    assert resp.json()["user"]["timezone"] == "UTC"
