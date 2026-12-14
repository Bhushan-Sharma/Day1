"""Claude provider (Anthropic Messages API, manual tool-use loop driven by the agent).

* Adaptive thinking is on (Claude Opus 5.5 always thinks; effort controls depth).
* Assistant content is replayed exactly as returned - thinking blocks included -
  and history is append-only, as the API requires.
* Server-side refusal fallbacks are enabled by default (ANTHROPIC_FALLBACKS=off to disable).
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import anthropic

from ..core.conversation import Message, ToolCall
from ..core.tools import ToolSpec
from .base import LLMError, LLMResponse

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str = "claude-opus-5-5",
        effort: str = "medium",
        max_tokens: int = 16000,
        fallbacks: Optional[str] = "default",
        client: Optional[anthropic.AsyncAnthropic] = None,
    ):
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.fallbacks = fallbacks if fallbacks not in (None, "", "off", "none") else None
        self.client = client or anthropic.AsyncAnthropic()

    # -- message conversion ------------------------------------------------
    def _to_api_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for m in messages:
            if m.role == "user":
                content = []
                if m.context:
                    content.append({"type": "text", "text": m.context})
                content.append({"type": "text", "text": m.text or "(empty message)"})
                out.append({"role": "user", "content": content})
            elif m.role == "assistant":
                content = m.raw.get(self.name)
                if content is None:  # produced by another provider or synthesised
                    content = []
                    if m.text:
                        content.append({"type": "text", "text": m.text})
                    for c in m.tool_calls:
                        content.append({"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments})
                    if not content:
                        content = [{"type": "text", "text": "(no response)"}]
                out.append({"role": "assistant", "content": content})
            elif m.role == "tool":
                out.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": r.tool_call_id,
                                "content": r.content,
                                "is_error": r.is_error,
                            }
                            for r in m.tool_results
                        ],
                    }
                )
        return out

    @staticmethod
    def _dump_block(block: Any) -> Dict[str, Any]:
        btype = getattr(block, "type", None)
        if btype == "text":
            return {"type": "text", "text": block.text}
        if btype == "tool_use":
            return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
        # thinking / redacted_thinking / fallback and any future block: replay unchanged
        return block.model_dump(mode="json", exclude_none=True)

    # -- request -----------------------------------------------------------
    async def complete(self, system: str, messages: List[Message], tools: List[ToolSpec]) -> LLMResponse:
        kwargs: Dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=self._to_api_messages(messages),
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
        )
        if tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools
            ]
        try:
            if self.fallbacks:
                response = await self.client.beta.messages.create(
                    betas=[FALLBACK_BETA], fallbacks=self.fallbacks, **kwargs
                )
            else:
                response = await self.client.messages.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise LLMError("Claude authentication failed - run `ant auth login` or set ANTHROPIC_API_KEY.") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Claude rate limit reached; please try again shortly.") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("Could not reach the Claude API.") from exc
        except TypeError as exc:  # SDK raises TypeError when no credentials are configured
            raise LLMError(
                "Claude credentials are not configured - run `ant auth login` or set ANTHROPIC_API_KEY."
            ) from exc

        if response.stop_reason == "refusal":
            return LLMResponse(
                text="I'm sorry, I can't help with that request.",
                stop_reason="refusal",
                raw={},  # do not replay a refused turn
            )

        texts: List[str] = []
        calls: List[ToolCall] = []
        for block in response.content:
            if block.type == "text":
                texts.append(block.text)
            elif block.type == "tool_use":
                args = block.input if isinstance(block.input, dict) else json.loads(block.input or "{}")
                calls.append(ToolCall(id=block.id, name=block.name, arguments=args))
        return LLMResponse(
            text="\n".join(t for t in texts if t).strip(),
            tool_calls=calls,
            stop_reason=response.stop_reason or "end_turn",
            raw={self.name: [self._dump_block(b) for b in response.content]},
        )
