"""The booking agent: one user message in, one reply out, with any number of tool calls between.

Pipeline per user message
-------------------------
1. Conversation Manager records the message (turn counter, last user message).
2. Intent Classifier produces an advisory hint (intent + likely business).
3. Runtime Context + Playbook Manager build the system prompt for the active environment.
4. Tool Registry exposes only the active environment's tools.
5. LLM reasons and calls tools; the registry executes them against the backend APIs
   (validation and confirmation guards run inside the tools, in code).
6. Loop until the LLM answers in text (the Response Generator), bounded by max_steps.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..llm.base import LLMError, LLMProvider
from ..playbooks import PlaybookManager
from .conversation import Message, Session, ToolResult
from .intent import IntentClassifier
from .prompts import build_system_prompt, build_turn_context
from .runtime import Clock
from .tools import ToolContext, ToolRegistry

log = logging.getLogger(__name__)


@dataclass
class AgentReply:
    text: str
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    state: Dict[str, Any] = field(default_factory=dict)


class BookingAgent:
    def __init__(
        self,
        llm: LLMProvider,
        registry: ToolRegistry,
        clients: Dict[str, Any],
        clock: Clock,
        playbooks: Optional[PlaybookManager] = None,
        intent_classifier: Optional[IntentClassifier] = None,
        max_steps: int = 10,
    ):
        self.llm = llm
        self.registry = registry
        self.clients = clients
        self.clock = clock
        self.playbooks = playbooks or PlaybookManager()
        self.intents = intent_classifier or IntentClassifier()
        self.max_steps = max_steps

    async def handle_message(self, session: Session, text: str) -> AgentReply:
        text = (text or "").strip()
        session.turn += 1
        session.last_user_message = text
        intent = self.intents.classify(text, session.runtime.active_environment)
        session.last_intent = intent.to_dict()
        session.history.append(
            Message(role="user", text=text, context=build_turn_context(session, self.clock, intent))
        )

        first_event = len(session.tool_events)
        ctx = ToolContext(session=session, clock=self.clock, clients=self.clients)
        reply_text: Optional[str] = None

        for _ in range(self.max_steps):
            env = session.runtime.active_environment  # may change mid-turn via select_business_context
            system = build_system_prompt(session, self.playbooks.get(env))
            tools = self.registry.specs_for(session)
            try:
                response = await self.llm.complete(system, session.history, tools)
            except Exception as exc:  # LLMError, or anything unexpected from a provider
                log.warning("LLM failure: %s", exc, exc_info=not isinstance(exc, LLMError))
                reply_text = (
                    "Sorry - I'm having trouble reaching my language service right now, so I couldn't "
                    "process that. Nothing has been booked. Please try again in a moment."
                )
                self._append_assistant_text(session, reply_text)
                break

            session.history.append(
                Message(role="assistant", text=response.text, tool_calls=response.tool_calls, raw=response.raw)
            )
            if not response.tool_calls:
                reply_text = response.text or "Sorry, I didn't catch that - could you rephrase?"
                break

            results: List[ToolResult] = []
            for call in response.tool_calls:
                results.append(await self.registry.execute(call, ctx))
            session.history.append(Message(role="tool", tool_results=results))
        else:
            reply_text = (
                "Sorry, I wasn't able to finish that request. Nothing new has been booked. "
                "Could you tell me again what you'd like to do?"
            )
            self._append_assistant_text(session, reply_text)

        events = [
            {"name": e.name, "arguments": e.arguments, "ok": e.ok, "result": e.result}
            for e in session.tool_events[first_event:]
        ]
        return AgentReply(text=reply_text or "", tool_calls=events, state=session.snapshot())

    @staticmethod
    def _append_assistant_text(session: Session, text: str) -> None:
        # Keeps the transcript alternating user/assistant after an aborted turn.
        session.history.append(Message(role="assistant", text=text))
