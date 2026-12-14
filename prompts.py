"""Prompts for the LLM and generic (domain-independent) user-facing messages.

Domain-specific wording lives in the playbooks' ``messages`` section.
"""
from __future__ import annotations

import json

INTENT_SYSTEM_PROMPT = """\
You are the language-understanding component of a booking agent that is embedded in a business application.
Read the user's latest message and fill the structured schema. You do NOT answer the user and you do NOT
decide what happens next -- you only extract what the user said in THIS message.

Rules
- Extract only values the user actually stated in this message. Never invent values; use null when absent.
- `domain`: "clinic" for medical/dental/appointment requests, "florist" for flowers/orders. If the host
  application's runtime environment is given, use it unless the user clearly asks for the other domain.
  Use "unknown" when it truly cannot be told (e.g. just "I want to make a booking").
- `service` must be one of the catalogue codes below (map "teeth cleaning" -> dental_cleaning). null if none fits.
- `product`: use a catalogue code when it clearly matches (e.g. "20 red roses" -> product red_roses, quantity 20);
  otherwise copy the user's words (e.g. "roses").
- `date`: convert relative dates ("tomorrow", "next Monday", "Dec 20") to ISO YYYY-MM-DD using today's date.
  This one field is used for both appointment dates and flower delivery dates. If the user gives a date you
  cannot resolve, copy their words.
- `time_preference`: "morning", "afternoon", "evening", "any", or exact 24-hour "HH:MM".
- `confirmation`: "yes"/"no" only when a confirmation is pending AND the message is a plain yes/no answer.
  If the user says yes/no but also changes something ("yes, but make it 3pm"), use "none" and fill the new value.
- `intent`: if the agent just asked a question and the user is answering it, use "provide_information".
  "I want to make a booking" with no details is intent book_appointment, domain unknown (unless the
  environment says otherwise).
- Short answers depend on what the agent last asked for (see context): a bare number after a quantity question
  is `quantity`; a bare name after a name question is `full_name`; etc.

Examples
"I want to book a dental cleaning appointment." -> intent=book_appointment, domain=clinic, service=dental_cleaning
"I want to order 20 red roses." -> intent=place_order, domain=florist, product=red_roses, quantity=20
"I want to make a booking." -> intent=book_appointment, domain=unknown (no other fields)

Service catalogue (code: name):
{services}

Product catalogue (code: name):
{products}
"""


def build_intent_system_prompt(services: list[dict], products: list[dict]) -> str:
    return INTENT_SYSTEM_PROMPT.format(
        services="\n".join(f"- {s['code']}: {s['name']}" for s in services),
        products="\n".join(f"- {p['code']}: {p['name']}" for p in products),
    )


def build_intent_user_message(text: str, context: dict) -> str:
    return (
        "Context from the application and conversation (JSON):\n"
        f"{json.dumps(context, indent=2, default=str)}\n\n"
        f"Latest user message:\n{text}"
    )


# ------------------------------------------------------- generic responses
GENERIC_MESSAGES = {
    "clarify_domain": (
        "I can help with two things: **booking a clinic appointment** or **ordering flowers**. "
        "Which one would you like to do?"
    ),
    "out_of_scope": (
        "Sorry, I can only help with {environment_label} requests in this application. "
        "Is there something {environment_label}-related I can do for you?"
    ),
    "help_generic": (
        "Hi! I can book clinic appointments and place flower orders. What would you like to do?"
    ),
    "error": "Sorry, something went wrong on my side and nothing was booked or ordered. {message}",
    "cancelled": "No problem — I've cancelled that request. Nothing was booked or ordered.",
    "nothing_pending": "There's nothing waiting for confirmation right now. What would you like to do?",
}
