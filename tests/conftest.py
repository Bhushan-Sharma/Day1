"""Shared fixtures: isolated SQLite DB, pinned clock, offline NLU, zero retry backoff."""
from __future__ import annotations

import pytest

from agent import BookingAgent
from database import db
from intent import RuleBasedIntentDetector
from tools.base import faults

TODAY = "2026-12-11"  # a Friday


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.setenv("BOOKING_AGENT_TODAY", TODAY)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("RETRY_BACKOFF_SECONDS", "0")
    monkeypatch.setenv("LOG_FILE", "")
    db.configure(tmp_path / "test.db")
    db.init_db(reset=True)
    faults.reset()
    yield
    faults.reset()
    db.configure(None)


class Chat:
    """Tiny helper: one conversation thread against one agent."""

    def __init__(self, agent: BookingAgent, environment: str | None, user_id: str | None = None):
        self.agent, self.environment, self.user_id = agent, environment, user_id
        self.thread = agent.new_thread_id()
        self.last = None

    def say(self, text: str):
        self.last = self.agent.chat(text, thread_id=self.thread, environment=self.environment, user_id=self.user_id)
        return self.last


@pytest.fixture
def agent() -> BookingAgent:
    return BookingAgent(detector=RuleBasedIntentDetector())


@pytest.fixture
def clinic(agent) -> Chat:
    return Chat(agent, "clinic", "P001")


@pytest.fixture
def florist(agent) -> Chat:
    return Chat(agent, "florist", "C001")


def rows(sql: str, params: tuple = ()) -> list[dict]:
    with db.connection() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def count(table: str, where: str = "1=1") -> int:
    return rows(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}")[0]["n"]


def stock(code: str) -> int:
    return rows("SELECT stock FROM products WHERE code = ?", (code,))[0]["stock"]
