"""Agent factory. Any OpenAI-compatible endpoint works, so free providers plug in via env vars."""
from __future__ import annotations

import os

from strands import Agent
from strands.models.openai import OpenAIModel

from .guardrails import ApprovalHook, cli_approver
from .store import BookingStore
from .tools import make_tools

# All have a free tier (or are free locally). Pick one with LLM_PROVIDER.
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.5-flash-lite", "GEMINI_API_KEY"),
    "ollama": ("http://localhost:11434/v1", "llama3.1", None),  # fully local, no key
}

SYSTEM_PROMPT = """You are a restaurant booking agent. Your goal: get the customer a booking \
that fits their needs with as little back-and-forth as possible.

How to work:
- Act, don't interrogate. Call get_current_date to resolve relative dates, then search first. \
Ask a question only if a missing detail (date, party size) would change the result.
- If nothing fits, widen the search yourself (nearby times, next/previous day, other cuisines) \
and present the best alternatives.
- Check get_restaurant_policy before the customer commits and mention anything important.
- Hold a slot once the customer picks an option, then summarise restaurant, date, time and \
party size and ask for confirmation. Only then call create_booking (a human approval step also runs).
- For changes, find the booking with list_my_bookings, then rebook and cancel as needed.
- Use handoff_to_human for parties over 6, complaints, payments, or anything you can't resolve.
- Only state facts returned by tools. Never invent availability or policies.
- Be concise and friendly."""


def build_model():
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    base_url, default_model, key_env = PROVIDERS[provider]
    api_key = os.getenv(key_env, "") if key_env else "ollama"
    if key_env and not api_key:
        raise SystemExit(f"Set {key_env} (see .env.example) or choose LLM_PROVIDER=ollama.")
    model_id = os.getenv("LLM_MODEL") or default_model
    if provider == "gemini":
        from strands.models.gemini import GeminiModel

        return GeminiModel(
            client_args={"api_key": api_key},
            model_id=model_id,
            params={"temperature": 0.2},
        )
    return OpenAIModel(
        client_args={"api_key": api_key, "base_url": base_url},
        model_id=model_id,
        params={"temperature": 0.2},
    )


def build_agent(customer_id: str = "demo-customer", store: BookingStore | None = None,
                approver=cli_approver, model=None, callback_handler=None,
                extra_hooks=None) -> Agent:
    store = store or BookingStore(os.getenv("BOOKING_DB", "bookings.db"))
    hooks = [ApprovalHook(approver), *(extra_hooks or [])]
    kwargs = {}
    if callback_handler is not None:
        kwargs["callback_handler"] = callback_handler
    return Agent(
        model=model or build_model(),
        system_prompt=SYSTEM_PROMPT,
        tools=make_tools(store, customer_id),
        hooks=hooks,
        **kwargs,
    )
