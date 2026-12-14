"""BookingAgent: the facade the CLI, Streamlit UI and tests talk to.

    agent = BookingAgent()
    reply = agent.chat("I want to book a dental cleaning", thread_id="t1", environment="clinic")

The runtime environment (and optionally the logged-in user) is passed explicitly on every call;
conversation state is kept per ``thread_id`` by a LangGraph checkpointer.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver

import config
from config import Environment, Settings, get_settings
from database import db
from graph import build_graph
from intent import IntentDetector, get_intent_detector

log = logging.getLogger("agent")


@dataclass
class AgentReply:
    text: str
    stage: str
    booking_status: str                 # none | pending_confirmation | confirmed | cancelled | failed | unverified
    booking: dict | None                # DB-verified booking/order record (only when confirmed)
    domain: str
    intent: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)


class BookingAgent:
    def __init__(self, settings: Settings | None = None, detector: IntentDetector | None = None, checkpointer=None):
        self.settings = settings or get_settings()
        db.init_db()
        self.detector = detector or get_intent_detector(self.settings)
        self.graph = build_graph(self.detector, self.settings, checkpointer or MemorySaver())

    @staticmethod
    def new_thread_id() -> str:
        return uuid.uuid4().hex

    def chat(
        self,
        message: str,
        thread_id: str = "default",
        environment: str | Environment | None = None,
        user_id: str | None = None,
    ) -> AgentReply:
        env = Environment.parse(environment).value
        cfg = {"configurable": {"thread_id": thread_id}, "recursion_limit": 60}
        out: dict[str, Any] = self.graph.invoke(
            {"messages": [HumanMessage(message)], "environment": env, "user_id": user_id}, cfg
        )
        booking_status = out.get("booking_status", "none")
        return AgentReply(
            text=out.get("response", ""),
            stage=out.get("stage", "idle"),
            booking_status=booking_status,
            booking=out.get("booking") if booking_status == "confirmed" and out.get("response_kind") == "success" else None,
            domain=out.get("domain", "unknown"),
            intent=out.get("intent", {}),
            state={k: out.get(k) for k in ("slots", "results", "pending_action", "stage", "awaiting")},
        )

    def get_state(self, thread_id: str) -> dict:
        return dict(self.graph.get_state({"configurable": {"thread_id": thread_id}}).values)
