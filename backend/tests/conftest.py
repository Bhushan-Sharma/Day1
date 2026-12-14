"""Fixtures: real PostgreSQL (migrated once per session, truncated per test), Redis DB 15
(flushed per test), and a scripted fake LLM provider in place of real ones."""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://uap:uap@localhost:5433/uap_test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/15")
os.environ["ENVIRONMENT"] = "test"
# Never call real LLM providers from tests, even if keys are in .env.
for _key in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GNEWS_API_KEY"):
    os.environ[_key] = ""

import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import text

from app.core.config import get_settings
from app.db.redis import get_redis
from app.db.session import get_engine, get_sessionmaker
from app.llm.gateway import LLMGateway, get_llm_gateway
from app.main import create_app
from app.orchestrator.graph import Orchestrator
from app.tools.catalog import all_tools
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry
from tests.fakes import FakeProvider

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
async def clean_state() -> AsyncIterator[None]:
    await get_redis().flushdb()
    yield
    async with get_engine().begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE users, user_sessions, conversations, messages, tool_executions, "
                "action_proposals CASCADE"
            )
        )


@pytest.fixture
def fake() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def gateway(fake: FakeProvider) -> LLMGateway:
    return LLMGateway([fake])


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
def registry() -> ToolRegistry:
    return ToolRegistry(all_tools(), get_settings())


@pytest.fixture
def executor(registry: ToolRegistry) -> ToolExecutor:
    return ToolExecutor(registry, get_sessionmaker(), get_redis(), sleep=_no_sleep)


@pytest.fixture
def app(gateway: LLMGateway, registry: ToolRegistry, executor: ToolExecutor):
    application = create_app()
    application.state.orchestrator = Orchestrator(gateway, InMemorySaver(), registry, executor)
    application.dependency_overrides[get_llm_gateway] = lambda: gateway
    return application


@pytest.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


@pytest.fixture
async def guest(client: AsyncClient) -> dict:
    """A client with an active guest session; returns the session response body."""
    resp = await client.post("/api/v1/session", json={"timezone": "Asia/Kolkata"})
    assert resp.status_code == 201, resp.text
    return resp.json()


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        events.append((lines["event"], json.loads(lines["data"])))
    return events


async def new_conversation(client: AsyncClient) -> str:
    resp = await client.post("/api/v1/conversations", json={})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def send(client: AsyncClient, conversation_id: str, content: str):
    resp = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages", json={"content": content}
    )
    return resp, (parse_sse(resp.text) if resp.status_code == 200 else [])
