from httpx import ASGITransport, AsyncClient

from tests.conftest import new_conversation


async def test_crud(client: AsyncClient, guest: dict):
    cid = await new_conversation(client)
    got = await client.get(f"/api/v1/conversations/{cid}")
    assert got.status_code == 200 and got.json()["title"] is None

    renamed = await client.patch(f"/api/v1/conversations/{cid}", json={"title": "Trip plan"})
    assert renamed.json()["title"] == "Trip plan"

    listed = await client.get("/api/v1/conversations")
    assert [c["id"] for c in listed.json()["items"]] == [cid]

    assert (await client.delete(f"/api/v1/conversations/{cid}")).status_code == 204
    assert (await client.get(f"/api/v1/conversations/{cid}")).status_code == 404
    assert (await client.get("/api/v1/conversations")).json()["items"] == []


async def test_pagination(client: AsyncClient, guest: dict):
    ids = [await new_conversation(client) for _ in range(3)]
    page1 = (await client.get("/api/v1/conversations", params={"limit": 2})).json()
    assert [c["id"] for c in page1["items"]] == ids[::-1][:2]
    assert page1["next_before"]
    page2 = (
        await client.get(
            "/api/v1/conversations", params={"limit": 2, "before": page1["next_before"]}
        )
    ).json()
    assert [c["id"] for c in page2["items"]] == [ids[0]]
    assert page2["next_before"] is None


async def test_guests_cannot_see_each_others_conversations(app, client: AsyncClient, guest: dict):
    cid = await new_conversation(client)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as other:
        await other.post("/api/v1/session")
        assert (await other.get(f"/api/v1/conversations/{cid}")).status_code == 404
        assert (await other.get(f"/api/v1/conversations/{cid}/messages")).status_code == 404
        resp = await other.post(f"/api/v1/conversations/{cid}/messages", json={"content": "hi"})
        assert resp.status_code == 404
        assert (await other.get("/api/v1/conversations")).json()["items"] == []
