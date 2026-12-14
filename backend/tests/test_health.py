from httpx import AsyncClient


async def test_live(client: AsyncClient):
    resp = await client.get("/api/v1/health/live")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_ready_checks_db_and_redis(client: AsyncClient):
    resp = await client.get("/api/v1/health/ready")
    assert resp.status_code == 200, resp.text
    assert resp.json()["checks"] == {"database": "ok", "redis": "ok"}


async def test_request_id_is_echoed(client: AsyncClient):
    resp = await client.get("/api/v1/health/live", headers={"X-Request-ID": "abc123"})
    assert resp.headers["x-request-id"] == "abc123"


async def test_unknown_route_is_problem_json(client: AsyncClient):
    resp = await client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["request_id"]


async def test_root_points_to_the_app(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["app"] == "http://localhost:5173" and body["health"] == "/api/v1/health/ready"
