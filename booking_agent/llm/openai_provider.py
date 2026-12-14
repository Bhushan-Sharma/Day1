"""OpenAI-compatible provider (Chat Completions with function calling).

Serves OpenAI itself and any OpenAI-compatible API by changing base_url / api_key:
xAI Grok (https://api.x.ai/v1) and Groq (https://api.groq.com/openai/v1) are
pre-configured in factory.py. The agent, tools, playbooks and guards are identical
whichever provider is selected.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..core.conversation import Message, ToolCall
from ..core.tools import ToolSpec
from .base import LLMError, LLMResponse


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        model: str = "gpt-4.1",
        client: Optional[Any] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        api_key_env: str = "OPENAI_API_KEY",
        label: str = "OpenAI",
    ):
        self.model = model
        self.base_url = base_url
        self.api_key = api_key
        self.api_key_env = api_key_env
        self.label = label
        self._client = client  # created on first use, so a missing key fails a chat turn, not startup

    @property
    def client(self) -> Any:
        if self._client is None:
            from openai import AsyncOpenAI  # imported lazily so the dependency is optional

            if not self.api_key:
                raise LLMError(f"{self.label} API key is not configured - set {self.api_key_env}.")
            self._client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def _to_api_messages(self, system: str, messages: List[Message]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m.role == "user":
                text = f"{m.context}\n\n{m.text}" if m.context else m.text
                out.append({"role": "user", "content": text})
            elif m.role == "assistant":
                msg: Dict[str, Any] = {"role": "assistant", "content": m.text or None}
                if m.tool_calls:
                    msg["tool_calls"] = [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                        }
                        for c in m.tool_calls
                    ]
                out.append(msg)
            elif m.role == "tool":
                for r in m.tool_results:
                    out.append({"role": "tool", "tool_call_id": r.tool_call_id, "content": r.content})
        return out

    async def complete(self, system: str, messages: List[Message], tools: List[ToolSpec]) -> LLMResponse:
        from openai import APIConnectionError, APIStatusError

        kwargs: Dict[str, Any] = {"model": self.model, "messages": self._to_api_messages(system, messages)}
        if tools:
            kwargs["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                for t in tools
            ]
        try:
            resp = await self.client.chat.completions.create(**kwargs)
        except APIStatusError as exc:
            raise LLMError(f"{self.label} API error {exc.status_code}: {exc.message}") from exc
        except APIConnectionError as exc:
            raise LLMError(f"Could not reach the {self.label} API.") from exc

        choice = resp.choices[0]
        calls = []
        for tc in choice.message.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"_invalid_json": tc.function.arguments}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))
        return LLMResponse(
            text=(choice.message.content or "").strip(),
            tool_calls=calls,
            stop_reason=choice.finish_reason or "stop",
        )
